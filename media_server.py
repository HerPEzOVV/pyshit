#!/usr/bin/env python3
"""
Multi-functional Python Media Server
Features:
- CLI interface for media management
- Web GUI for browser-based control
- Media organization and categorization
- File transfer and streaming support
- Metadata extraction and tagging
"""

import os
import sys
import json
import shutil
import hashlib
import argparse
import threading
import mimetypes
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from http.server import HTTPServer, SimpleHTTPRequestHandler
import urllib.parse

# Try to import optional dependencies
try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import mutagen
    HAS_MUTAGEN = True
except ImportError:
    HAS_MUTAGEN = False


@dataclass
class MediaFile:
    """Represents a media file with metadata"""
    path: str
    filename: str
    size: int
    created: float
    modified: float
    media_type: str  # image, video, audio, document
    mime_type: str
    hash: str
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}
    
    def to_dict(self) -> Dict:
        return asdict(self)


class MediaDatabase:
    """Manages media file database and organization"""
    
    def __init__(self, db_path: str = "media_db.json"):
        self.db_path = Path(db_path)
        self.files: Dict[str, MediaFile] = {}
        self.categories: Dict[str, List[str]] = {
            "images": [],
            "videos": [],
            "audio": [],
            "documents": [],
            "other": []
        }
        self.load()
    
    def load(self):
        """Load database from file"""
        if self.db_path.exists():
            try:
                with open(self.db_path, 'r') as f:
                    data = json.load(f)
                    self.files = {k: MediaFile(**v) for k, v in data.get('files', {}).items()}
                    self.categories = data.get('categories', self.categories)
            except Exception as e:
                print(f"Warning: Could not load database: {e}")
    
    def save(self):
        """Save database to file"""
        data = {
            'files': {k: v.to_dict() for k, v in self.files.items()},
            'categories': self.categories
        }
        with open(self.db_path, 'w') as f:
            json.dump(data, f, indent=2)
    
    def add_file(self, filepath: str) -> Optional[MediaFile]:
        """Add a file to the database"""
        path = Path(filepath)
        if not path.exists():
            return None
        
        # Calculate file hash
        file_hash = self._calculate_hash(path)
        
        # Get file stats
        stat = path.stat()
        
        # Determine media type
        mime_type, _ = mimetypes.guess_type(str(path))
        media_type = self._get_media_type(mime_type, path.suffix)
        
        # Extract metadata
        metadata = self._extract_metadata(path, mime_type)
        
        media_file = MediaFile(
            path=str(path.absolute()),
            filename=path.name,
            size=stat.st_size,
            created=stat.st_ctime,
            modified=stat.st_mtime,
            media_type=media_type,
            mime_type=mime_type or "application/octet-stream",
            hash=file_hash,
            metadata=metadata
        )
        
        file_key = str(path.absolute())
        self.files[file_key] = media_file
        
        # Add to category
        if media_type in self.categories:
            if file_key not in self.categories[media_type]:
                self.categories[media_type].append(file_key)
        else:
            if file_key not in self.categories["other"]:
                self.categories["other"].append(file_key)
        
        self.save()
        return media_file
    
    def remove_file(self, filepath: str) -> bool:
        """Remove a file from the database"""
        file_key = str(Path(filepath).absolute())
        if file_key in self.files:
            media_file = self.files[file_key]
            # Remove from categories
            for category in self.categories.values():
                if file_key in category:
                    category.remove(file_key)
            del self.files[file_key]
            self.save()
            return True
        return False
    
    def search(self, query: str) -> List[MediaFile]:
        """Search files by name or metadata"""
        results = []
        query_lower = query.lower()
        for file in self.files.values():
            if (query_lower in file.filename.lower() or 
                query_lower in file.path.lower() or
                any(query_lower in str(v).lower() for v in file.metadata.values())):
                results.append(file)
        return results
    
    def get_by_category(self, category: str) -> List[MediaFile]:
        """Get all files in a category"""
        if category not in self.categories:
            return []
        return [self.files[key] for key in self.categories[category] if key in self.files]
    
    def get_statistics(self) -> Dict:
        """Get database statistics"""
        stats = {
            "total_files": len(self.files),
            "total_size": sum(f.size for f in self.files.values()),
            "by_type": {}
        }
        for category, file_keys in self.categories.items():
            count = len([k for k in file_keys if k in self.files])
            if count > 0:
                stats["by_type"][category] = count
        return stats
    
    def _calculate_hash(self, path: Path) -> str:
        """Calculate SHA256 hash of file"""
        sha256 = hashlib.sha256()
        with open(path, 'rb') as f:
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        return sha256.hexdigest()
    
    def _get_media_type(self, mime_type: Optional[str], suffix: str) -> str:
        """Determine media type from mime type or extension"""
        if mime_type:
            if mime_type.startswith('image/'):
                return 'images'
            elif mime_type.startswith('video/'):
                return 'videos'
            elif mime_type.startswith('audio/'):
                return 'audio'
            elif mime_type.startswith('text/') or mime_type in ['application/pdf', 'application/msword']:
                return 'documents'
        
        # Fallback to extension
        suffix = suffix.lower()
        if suffix in ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp', '.svg']:
            return 'images'
        elif suffix in ['.mp4', '.avi', '.mkv', '.mov', '.wmv', '.flv']:
            return 'videos'
        elif suffix in ['.mp3', '.wav', '.flac', '.aac', '.ogg', '.wma']:
            return 'audio'
        elif suffix in ['.txt', '.pdf', '.doc', '.docx', '.rtf']:
            return 'documents'
        
        return 'other'
    
    def _extract_metadata(self, path: Path, mime_type: Optional[str]) -> Dict:
        """Extract metadata from media file"""
        metadata = {}
        
        # Image metadata
        if HAS_PIL and mime_type and mime_type.startswith('image/'):
            try:
                with Image.open(path) as img:
                    metadata['width'] = img.width
                    metadata['height'] = img.height
                    metadata['format'] = img.format
                    metadata['mode'] = img.mode
            except Exception:
                pass
        
        # Audio metadata
        if HAS_MUTAGEN and mime_type and mime_type.startswith('audio/'):
            try:
                audio = mutagen.File(path)
                if audio:
                    if hasattr(audio, 'info') and audio.info:
                        if hasattr(audio.info, 'length'):
                            metadata['duration'] = audio.info.length
                        if hasattr(audio.info, 'bitrate'):
                            metadata['bitrate'] = audio.info.bitrate
                    # Tags
                    if hasattr(audio, 'tags') and audio.tags:
                        for key, value in audio.tags.items():
                            metadata[key] = str(value)
            except Exception:
                pass
        
        return metadata


class MediaServer:
    """HTTP server for media management and streaming"""
    
    def __init__(self, host: str, port: int, media_dir: str, db: MediaDatabase):
        self.host = host
        self.port = port
        self.media_dir = Path(media_dir)
        self.db = db
        self.server = None
    
    def start(self):
        """Start the HTTP server"""
        handler = self._create_handler()
        self.server = HTTPServer((self.host, self.port), handler)
        print(f"Starting media server on http://{self.host}:{self.port}")
        print(f"Serving files from: {self.media_dir.absolute()}")
        self.server.serve_forever()
    
    def stop(self):
        """Stop the HTTP server"""
        if self.server:
            self.server.shutdown()
    
    def _create_handler(self):
        """Create request handler with custom routes"""
        server = self
        
        class MediaHandler(SimpleHTTPRequestHandler):
            def do_GET(self):
                parsed_path = urllib.parse.urlparse(self.path)
                path = parsed_path.path
                query = urllib.parse.parse_qs(parsed_path.query)
                
                # API routes
                if path.startswith('/api/'):
                    self.handle_api(path, query)
                elif path == '/':
                    self.send_web_gui()
                else:
                    # Serve static files
                    super().do_GET()
            
            def do_POST(self):
                parsed_path = urllib.parse.urlparse(self.path)
                path = parsed_path.path
                
                content_length = int(self.headers.get('Content-Length', 0))
                body = self.rfile.read(content_length).decode('utf-8') if content_length > 0 else '{}'
                
                try:
                    data = json.loads(body) if body else {}
                except json.JSONDecodeError:
                    data = {}
                
                if path.startswith('/api/'):
                    self.handle_api_post(path, data)
                else:
                    self.send_error(404, "Not Found")
            
            def handle_api(self, path: str, query: Dict):
                """Handle API GET requests"""
                response = {}
                
                if path == '/api/files':
                    category = query.get('category', [None])[0]
                    if category:
                        files = server.db.get_by_category(category)
                    else:
                        files = list(server.db.files.values())
                    response = {'files': [f.to_dict() for f in files]}
                
                elif path == '/api/search':
                    q = query.get('q', [''])[0]
                    files = server.db.search(q)
                    response = {'files': [f.to_dict() for f in files]}
                
                elif path == '/api/stats':
                    response = server.db.get_statistics()
                
                elif path == '/api/categories':
                    response = {'categories': list(server.db.categories.keys())}
                
                else:
                    self.send_error(404, "API endpoint not found")
                    return
                
                self.send_json_response(response)
            
            def handle_api_post(self, path: str, data: Dict):
                """Handle API POST requests"""
                response = {}
                
                if path == '/api/add':
                    filepath = data.get('path')
                    if filepath:
                        result = server.db.add_file(filepath)
                        if result:
                            response = {'success': True, 'file': result.to_dict()}
                        else:
                            response = {'success': False, 'error': 'File not found'}
                    else:
                        response = {'success': False, 'error': 'No path provided'}
                
                elif path == '/api/remove':
                    filepath = data.get('path')
                    if filepath:
                        success = server.db.remove_file(filepath)
                        response = {'success': success}
                    else:
                        response = {'success': False, 'error': 'No path provided'}
                
                elif path == '/api/scan':
                    directory = data.get('dir', str(server.media_dir))
                    recursive = data.get('recursive', True)
                    count = server.scan_directory(directory, recursive)
                    response = {'success': True, 'files_added': count}
                
                else:
                    self.send_error(404, "API endpoint not found")
                    return
                
                self.send_json_response(response)
            
            def send_web_gui(self):
                """Send the web GUI HTML page"""
                html = self._generate_html()
                self.send_response(200)
                self.send_header('Content-type', 'text/html')
                self.end_headers()
                self.wfile.write(html.encode('utf-8'))
            
            def send_json_response(self, data: Dict):
                """Send JSON response"""
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(json.dumps(data).encode('utf-8'))
            
            def _generate_html(self) -> str:
                """Generate HTML for web GUI"""
                return '''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Media Server</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f5; }
        .container { max-width: 1400px; margin: 0 auto; padding: 20px; }
        header { background: #2c3e50; color: white; padding: 20px; margin-bottom: 20px; border-radius: 8px; }
        h1 { margin-bottom: 10px; }
        .stats { display: flex; gap: 20px; flex-wrap: wrap; }
        .stat-card { background: white; padding: 15px; border-radius: 8px; flex: 1; min-width: 150px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .stat-value { font-size: 24px; font-weight: bold; color: #2c3e50; }
        .stat-label { color: #7f8c8d; font-size: 14px; }
        .controls { background: white; padding: 20px; border-radius: 8px; margin-bottom: 20px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .control-group { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin-bottom: 10px; }
        input, select, button { padding: 10px; border: 1px solid #ddd; border-radius: 4px; font-size: 14px; }
        input { flex: 1; min-width: 200px; }
        button { background: #3498db; color: white; border: none; cursor: pointer; transition: background 0.3s; }
        button:hover { background: #2980b9; }
        button.danger { background: #e74c3c; }
        button.danger:hover { background: #c0392b; }
        button.success { background: #27ae60; }
        button.success:hover { background: #219a52; }
        .tabs { display: flex; gap: 5px; margin-bottom: 20px; }
        .tab { padding: 10px 20px; background: white; border: none; cursor: pointer; border-radius: 4px 4px 0 0; }
        .tab.active { background: #3498db; color: white; }
        .content { background: white; padding: 20px; border-radius: 0 8px 8px 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .file-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 20px; }
        .file-card { border: 1px solid #eee; border-radius: 8px; overflow: hidden; transition: transform 0.2s; }
        .file-card:hover { transform: translateY(-2px); box-shadow: 0 4px 8px rgba(0,0,0,0.1); }
        .file-preview { height: 150px; background: #ecf0f1; display: flex; align-items: center; justify-content: center; overflow: hidden; }
        .file-preview img { max-width: 100%; max-height: 100%; object-fit: contain; }
        .file-preview .icon { font-size: 48px; color: #95a5a6; }
        .file-info { padding: 15px; }
        .file-name { font-weight: bold; margin-bottom: 5px; word-break: break-word; }
        .file-meta { font-size: 12px; color: #7f8c8d; }
        .file-actions { display: flex; gap: 5px; margin-top: 10px; }
        .file-actions button { flex: 1; padding: 5px; font-size: 12px; }
        .log { background: #2c3e50; color: #ecf0f1; padding: 15px; border-radius: 8px; font-family: monospace; font-size: 12px; max-height: 200px; overflow-y: auto; }
        .hidden { display: none; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>🎬 Media Server</h1>
            <p>Manage and organize your media files</p>
        </header>
        
        <div class="stats" id="stats"></div>
        
        <div class="controls">
            <div class="control-group">
                <input type="text" id="searchInput" placeholder="Search files...">
                <button onclick="searchFiles()">Search</button>
                <button onclick="loadAllFiles()">Show All</button>
            </div>
            <div class="control-group">
                <input type="text" id="filePath" placeholder="File path to add">
                <button class="success" onclick="addFile()">Add File</button>
                <input type="text" id="scanDir" placeholder="Directory to scan" value="''' + str(server.media_dir.absolute()) + '''">
                <button class="success" onclick="scanDirectory()">Scan Directory</button>
            </div>
        </div>
        
        <div class="tabs">
            <button class="tab active" onclick="switchTab('files')">Files</button>
            <button class="tab" onclick="switchTab('images')">Images</button>
            <button class="tab" onclick="switchTab('videos')">Videos</button>
            <button class="tab" onclick="switchTab('audio')">Audio</button>
            <button class="tab" onclick="switchTab('documents')">Documents</button>
        </div>
        
        <div class="content">
            <div id="fileGrid" class="file-grid"></div>
        </div>
        
        <div style="margin-top: 20px;">
            <h3>Activity Log</h3>
            <div class="log" id="log"></div>
        </div>
    </div>
    
    <script>
        let currentCategory = null;
        
        function log(message) {
            const logDiv = document.getElementById('log');
            const time = new Date().toLocaleTimeString();
            logDiv.innerHTML += `[${time}] ${message}\\n`;
            logDiv.scrollTop = logDiv.scrollHeight;
        }
        
        async function apiCall(endpoint, method = 'GET', data = null) {
            const options = {
                method,
                headers: { 'Content-Type': 'application/json' }
            };
            if (data) options.body = JSON.stringify(data);
            
            try {
                const response = await fetch(endpoint, options);
                return await response.json();
            } catch (error) {
                log(`Error: ${error.message}`);
                return null;
            }
        }
        
        async function loadStats() {
            const stats = await apiCall('/api/stats');
            if (stats) {
                document.getElementById('stats').innerHTML = `
                    <div class="stat-card">
                        <div class="stat-value">${stats.total_files}</div>
                        <div class="stat-label">Total Files</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-value">${(stats.total_size / 1024 / 1024).toFixed(2)} MB</div>
                        <div class="stat-label">Total Size</div>
                    </div>
                    ${Object.entries(stats.by_type || {}).map(([type, count]) => `
                        <div class="stat-card">
                            <div class="stat-value">${count}</div>
                            <div class="stat-label">${type.charAt(0).toUpperCase() + type.slice(1)}</div>
                        </div>
                    `).join('')}
                `;
            }
        }
        
        function renderFileCard(file) {
            const icon = getFileIcon(file.media_type);
            const preview = file.media_type === 'images' 
                ? `<img src="file://${file.path}" alt="${file.filename}" onerror="this.style.display='none';this.nextElementSibling.style.display='block'"><span class="icon" style="display:none">${icon}</span>`
                : `<span class="icon">${icon}</span>`;
            
            return `
                <div class="file-card">
                    <div class="file-preview">${preview}</div>
                    <div class="file-info">
                        <div class="file-name">${file.filename}</div>
                        <div class="file-meta">
                            ${formatSize(file.size)} • ${new Date(file.modified * 1000).toLocaleDateString()}
                        </div>
                        ${file.metadata.duration ? `<div class="file-meta">Duration: ${formatDuration(file.metadata.duration)}</div>` : ''}
                        ${file.metadata.width && file.metadata.height ? `<div class="file-meta">${file.metadata.width}x${file.metadata.height}</div>` : ''}
                        <div class="file-actions">
                            <button onclick="viewFile('${file.path}')">View</button>
                            <button class="danger" onclick="removeFile('${file.path}')">Remove</button>
                        </div>
                    </div>
                </div>
            `;
        }
        
        function getFileIcon(type) {
            const icons = {
                'images': '🖼️',
                'videos': '🎬',
                'audio': '🎵',
                'documents': '📄',
                'other': '📁'
            };
            return icons[type] || '📁';
        }
        
        function formatSize(bytes) {
            if (bytes < 1024) return bytes + ' B';
            if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
            return (bytes / 1024 / 1024).toFixed(1) + ' MB';
        }
        
        function formatDuration(seconds) {
            const mins = Math.floor(seconds / 60);
            const secs = Math.floor(seconds % 60);
            return `${mins}:${secs.toString().padStart(2, '0')}`;
        }
        
        async function loadFiles(category = null) {
            currentCategory = category;
            let url = '/api/files';
            if (category) url += `?category=${category}`;
            
            const data = await apiCall(url);
            const grid = document.getElementById('fileGrid');
            
            if (data && data.files) {
                if (data.files.length === 0) {
                    grid.innerHTML = '<p>No files found</p>';
                } else {
                    grid.innerHTML = data.files.map(renderFileCard).join('');
                }
            }
        }
        
        async function searchFiles() {
            const query = document.getElementById('searchInput').value;
            if (!query) {
                loadAllFiles();
                return;
            }
            
            const data = await apiCall(`/api/search?q=${encodeURIComponent(query)}`);
            const grid = document.getElementById('fileGrid');
            
            if (data && data.files) {
                grid.innerHTML = data.files.map(renderFileCard).join('');
            }
        }
        
        async function addFile() {
            const path = document.getElementById('filePath').value;
            if (!path) {
                log('Please enter a file path');
                return;
            }
            
            const result = await apiCall('/api/add', 'POST', { path });
            if (result && result.success) {
                log(`Added: ${result.file.filename}`);
                loadStats();
                loadFiles(currentCategory);
                document.getElementById('filePath').value = '';
            } else {
                log(`Failed to add file: ${result?.error || 'Unknown error'}`);
            }
        }
        
        async function scanDirectory() {
            const dir = document.getElementById('scanDir').value;
            if (!dir) {
                log('Please enter a directory path');
                return;
            }
            
            log(`Scanning directory: ${dir}`);
            const result = await apiCall('/api/scan', 'POST', { dir });
            if (result && result.success) {
                log(`Scan complete: ${result.files_added} files added`);
                loadStats();
                loadFiles(currentCategory);
            } else {
                log(`Scan failed: ${result?.error || 'Unknown error'}`);
            }
        }
        
        async function removeFile(path) {
            if (!confirm('Remove this file from database?')) return;
            
            const result = await apiCall('/api/remove', 'POST', { path });
            if (result && result.success) {
                log('File removed from database');
                loadStats();
                loadFiles(currentCategory);
            } else {
                log('Failed to remove file');
            }
        }
        
        function viewFile(path) {
            window.open('file://' + path, '_blank');
        }
        
        function loadAllFiles() {
            document.getElementById('searchInput').value = '';
            loadFiles(null);
        }
        
        function switchTab(category) {
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            event.target.classList.add('active');
            
            if (category === 'files') {
                loadFiles(null);
            } else {
                loadFiles(category);
            }
        }
        
        // Initialize
        loadStats();
        loadAllFiles();
        
        // Auto-refresh stats every 30 seconds
        setInterval(loadStats, 30000);
    </script>
</body>
</html>'''
            
            def log_message(self, format, *args):
                """Override to suppress default logging"""
                pass
        
        return MediaHandler
    
    def scan_directory(self, directory: str, recursive: bool = True) -> int:
        """Scan a directory and add all media files"""
        dir_path = Path(directory)
        if not dir_path.exists():
            return 0
        
        count = 0
        pattern = '**/*' if recursive else '*'
        
        for filepath in dir_path.glob(pattern):
            if filepath.is_file():
                if self.db.add_file(str(filepath)):
                    count += 1
        
        return count


class CLI:
    """Command-line interface for media server"""
    
    def __init__(self):
        self.db = MediaDatabase()
        self.server = None
        self.server_thread = None
    
    def run(self, args):
        """Run CLI command"""
        if args.command == 'add':
            self.cmd_add(args.file)
        elif args.command == 'remove':
            self.cmd_remove(args.file)
        elif args.command == 'list':
            self.cmd_list(args.category)
        elif args.command == 'search':
            self.cmd_search(args.query)
        elif args.command == 'scan':
            self.cmd_scan(args.directory, args.recursive)
        elif args.command == 'stats':
            self.cmd_stats()
        elif args.command == 'serve':
            self.cmd_serve(args.host, args.port, args.directory)
        elif args.command == 'export':
            self.cmd_export(args.output)
        elif args.command == 'import':
            self.cmd_import(args.input)
        else:
            print("Unknown command. Use --help for usage.")
    
    def cmd_add(self, filepath: str):
        """Add a file to the database"""
        result = self.db.add_file(filepath)
        if result:
            print(f"✓ Added: {result.filename}")
            print(f"  Type: {result.media_type}")
            print(f"  Size: {result.size} bytes")
            print(f"  Hash: {result.hash[:16]}...")
        else:
            print(f"✗ Failed to add: {filepath}")
    
    def cmd_remove(self, filepath: str):
        """Remove a file from the database"""
        if self.db.remove_file(filepath):
            print(f"✓ Removed: {filepath}")
        else:
            print(f"✗ File not found in database: {filepath}")
    
    def cmd_list(self, category: Optional[str]):
        """List files in database"""
        if category:
            files = self.db.get_by_category(category)
            print(f"\n{category.upper()} ({len(files)} files):")
        else:
            files = list(self.db.files.values())
            print(f"\nALL FILES ({len(files)} files):")
        
        print("-" * 80)
        for file in files[:50]:  # Limit output
            size_str = f"{file.size / 1024 / 1024:.1f}MB" if file.size > 1024*1024 else f"{file.size / 1024:.1f}KB"
            print(f"{file.filename:<40} {size_str:>8}  {file.media_type}")
        
        if len(files) > 50:
            print(f"... and {len(files) - 50} more files")
    
    def cmd_search(self, query: str):
        """Search for files"""
        results = self.db.search(query)
        print(f"\nSearch results for '{query}' ({len(results)} matches):")
        print("-" * 80)
        for file in results:
            print(f"{file.path}")
    
    def cmd_scan(self, directory: str, recursive: bool):
        """Scan directory for media files"""
        print(f"Scanning {directory}{' recursively' if recursive else ''}...")
        count = 0
        dir_path = Path(directory)
        
        if not dir_path.exists():
            print(f"✗ Directory not found: {directory}")
            return
        
        pattern = '**/*' if recursive else '*'
        for filepath in dir_path.glob(pattern):
            if filepath.is_file():
                result = self.db.add_file(str(filepath))
                if result:
                    count += 1
                    if count % 10 == 0:
                        print(f"  Processed {count} files...")
        
        print(f"✓ Scan complete: {count} files added")
    
    def cmd_stats(self):
        """Show database statistics"""
        stats = self.db.get_statistics()
        print("\n=== MEDIA DATABASE STATISTICS ===")
        print(f"Total Files: {stats['total_files']}")
        print(f"Total Size: {stats['total_size'] / 1024 / 1024:.2f} MB")
        print("\nBy Type:")
        for media_type, count in stats['by_type'].items():
            print(f"  {media_type}: {count}")
    
    def cmd_serve(self, host: str, port: int, directory: Optional[str]):
        """Start the web server"""
        media_dir = directory or os.getcwd()
        self.server = MediaServer(host, port, media_dir, self.db)
        
        print(f"\nStarting Media Server...")
        print(f"URL: http://{host}:{port}")
        print(f"Media Directory: {media_dir}")
        print("\nPress Ctrl+C to stop\n")
        
        try:
            self.server.start()
        except KeyboardInterrupt:
            print("\nShutting down server...")
            self.server.stop()
    
    def cmd_export(self, output: str):
        """Export database to JSON"""
        data = {
            'files': {k: v.to_dict() for k, v in self.db.files.items()},
            'categories': self.db.categories
        }
        with open(output, 'w') as f:
            json.dump(data, f, indent=2)
        print(f"✓ Exported {len(self.db.files)} files to {output}")
    
    def cmd_import(self, input_file: str):
        """Import database from JSON"""
        try:
            with open(input_file, 'r') as f:
                data = json.load(f)
            
            # Merge with existing database
            for key, file_data in data.get('files', {}).items():
                if key not in self.db.files:
                    self.db.files[key] = MediaFile(**file_data)
            
            # Merge categories
            for category, file_keys in data.get('categories', {}).items():
                if category in self.db.categories:
                    for key in file_keys:
                        if key not in self.db.categories[category]:
                            self.db.categories[category].append(key)
            
            self.db.save()
            print(f"✓ Imported database from {input_file}")
            print(f"  Total files: {len(self.db.files)}")
        except Exception as e:
            print(f"✗ Import failed: {e}")


def main():
    parser = argparse.ArgumentParser(
        description='Multi-functional Media Server with CLI and Web GUI',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s add /path/to/file.jpg          Add a single file
  %(prog)s scan /path/to/media --recurse  Scan directory recursively
  %(prog)s list --category images         List all images
  %(prog)s search "vacation"              Search for files
  %(prog)s serve --port 8080              Start web server
  %(prog)s stats                          Show statistics
  %(prog)s export backup.json             Export database
  %(prog)s import backup.json             Import database
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Add command
    add_parser = subparsers.add_parser('add', help='Add a file to the database')
    add_parser.add_argument('file', help='Path to the file')
    
    # Remove command
    remove_parser = subparsers.add_parser('remove', help='Remove a file from the database')
    remove_parser.add_argument('file', help='Path to the file')
    
    # List command
    list_parser = subparsers.add_parser('list', help='List files in the database')
    list_parser.add_argument('--category', '-c', choices=['images', 'videos', 'audio', 'documents', 'other'],
                            help='Filter by category')
    
    # Search command
    search_parser = subparsers.add_parser('search', help='Search for files')
    search_parser.add_argument('query', help='Search query')
    
    # Scan command
    scan_parser = subparsers.add_parser('scan', help='Scan directory for media files')
    scan_parser.add_argument('directory', help='Directory to scan')
    scan_parser.add_argument('--recursive', '-r', action='store_true', default=True,
                            help='Scan recursively (default: True)')
    scan_parser.add_argument('--no-recursive', '-n', action='store_false', dest='recursive',
                            help='Scan only top-level directory')
    
    # Stats command
    stats_parser = subparsers.add_parser('stats', help='Show database statistics')
    
    # Serve command
    serve_parser = subparsers.add_parser('serve', help='Start the web server')
    serve_parser.add_argument('--host', default='0.0.0.0', help='Host to bind to (default: 0.0.0.0)')
    serve_parser.add_argument('--port', '-p', type=int, default=8000, help='Port to use (default: 8000)')
    serve_parser.add_argument('--directory', '-d', help='Media directory to serve')
    
    # Export command
    export_parser = subparsers.add_parser('export', help='Export database to JSON')
    export_parser.add_argument('output', help='Output file path')
    
    # Import command
    import_parser = subparsers.add_parser('import', help='Import database from JSON')
    import_parser.add_argument('input', help='Input file path')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        sys.exit(1)
    
    cli = CLI()
    cli.run(args)


if __name__ == '__main__':
    main()
