# Local Media Downloader

A completely FREE, local-only application to download high-quality audio and video. Built with Python, yt-dlp, and **PySide6 (Qt)**.

**No Ads. No Subscriptions. No Accounts.**

## Features
- **High Quality Audio**: Downloads best available audio and converts to 320kbps MP3.
- **High Quality Video**: Merges best video + best audio streams into MP4.
- **Batch Processing**: Paste multiple links to download them all at once.
- **Privacy Focused**: Runs entirely locally. No API keys required.
- **Modern UI**: Full dark mode interface using the robust Qt framework.

## Prerequisites
- **Python 3.8+**: Ensure you have Python installed.
- **FFmpeg**: Required for media processing.
    - **Mac**: `brew install ffmpeg`
    - **Windows**: [Download FFmpeg](https://ffmpeg.org/download.html)
    - **Linux**: `sudo apt install ffmpeg`

## Installation (Virtual Environment)

It is **CRITICAL** to install dependencies in a virtual environment to keep your system clean.

1.  **Open Terminal / Command Prompt** inside this project folder.

2.  **Create the Virtual Environment**:
    ```bash
    # Mac / Linux
    python3 -m venv venv

    # Windows
    python -m venv venv
    ```

3.  **Activate the Virtual Environment**:
    ```bash
    # Mac / Linux
    source venv/bin/activate

    # Windows
    venv\Scripts\activate
    ```

4.  **Install Dependencies**:
    ```bash
    pip install -r requirements.txt
    ```

## Usage

1.  Ensure your virtual environment is activated.
2.  **Run the Application**:
    - **Option A (Easy)**: Double-click the `run.command` file in the project folder.
    - **Option B (Terminal)**:
      ```bash
      python main.py
      ```
3.  **Paste Links**: One URL per line.
4.  **Select Mode**:
    - **Audio Only**: Best for music/podcasts.
    - **Video + Audio**: Best for watching offline.
5.  **Select Folder**: Choose where to save files.
6.  **Download**: Click start and watch the progress.

## Disclaimer
This tool is for **Educational Use Only**.
- Only download content you own or have permission to download.
- Respect copyright laws and terms of service of the websites you visit.
- The developers are not responsible for misuse of this software.

## Cleanup
To delete the app, simply remove the project folder. Nothing is installed globally.
