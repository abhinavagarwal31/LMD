import os
import yt_dlp
import threading

class MediaDownloader:
    def __init__(self):
        pass

    def _progress_hook(self, d, callback):
        """
        Adapter to send progress data to the UI callback.
        """
        if d['status'] == 'downloading':
            try:
                # Calculate percentage
                total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                downloaded = d.get('downloaded_bytes') or 0
                percentage = (downloaded / total) * 100 if total > 0 else 0
                
                # Get filename (or title if available)
                filename = os.path.basename(d.get('filename', 'Unknown'))
                
                callback({
                    'status': 'downloading',
                    'filename': filename,
                    'percentage': percentage,
                    'speed': d.get('speed_str', 'N/A'),
                    'eta': d.get('eta_str', 'N/A')
                })
            except Exception as e:
                print(f"Error in progress hook: {e}")

        elif d['status'] == 'finished':
            callback({
                'status': 'finished',
                'filename': os.path.basename(d.get('filename', 'Unknown')),
                'percentage': 100
            })
        elif d['status'] == 'error':
             callback({
                'status': 'error',
                'filename': 'Error',
                'percentage': 0
            })

    def download_audio(self, urls, output_path, progress_callback):
        """
        Downloads audio from the provided URLs.
        """
        ydl_opts = {
            'format': 'bestaudio/best',
            'outtmpl': os.path.join(output_path, '%(title)s.%(ext)s'),
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '320',
            }],
            'progress_hooks': [lambda d: self._progress_hook(d, progress_callback)],
            'quiet': True,
            'no_warnings': True,
        }

        self._run_download(urls, ydl_opts, progress_callback)

    def download_video(self, urls, output_path, progress_callback):
        """
        Downloads video with audio from the provided URLs.
        """
        ydl_opts = {
            'format': 'bestvideo+bestaudio/best',
            'outtmpl': os.path.join(output_path, '%(title)s.%(ext)s'),
            'merge_output_format': 'mp4',
            'progress_hooks': [lambda d: self._progress_hook(d, progress_callback)],
            'quiet': True,
            'no_warnings': True,
        }
        
        self._run_download(urls, ydl_opts, progress_callback)

    def _run_download(self, urls, opts, callback):
        """
        Internal method to run the download process.
        """
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                # Process URLs one by one to better track start/fail at the top level if needed, 
                # but yt-dlp handles lists well. We pass the list to let yt-dlp handle it.
                # However, for per-URL failure tracking in UI, it might be better to loop here.
                # The requirement says "download all links together as a single batch".
                # But also "Show success / failure status per link."
                # If we pass a list to ydl.download, if one fails, it might stop or print error.
                # To ensure we continue and track each, let's iterate.
                
                for url in urls:
                    url = url.strip()
                    if not url: continue
                    
                    # Notify start
                    callback({'status': 'starting', 'url': url, 'percentage': 0})
                    
                    try:
                        ydl.download([url])
                        # 'finished' hook handles success
                    except Exception as e:
                        callback({'status': 'error', 'url': url, 'error': str(e)})
                        
        except Exception as e:
            callback({'status': 'critical_error', 'error': str(e)})

if __name__ == "__main__":
    # Test stub
    def mock_callback(data):
        print(f"Callback: {data}")
    
    dl = MediaDownloader()
    # dl.download_audio(['https://www.youtube.com/watch?v=dQw4w9WgXcQ'], '.', mock_callback)
