import sys
import os
import requests
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLineEdit, QPushButton, QLabel, QMessageBox, QProgressBar)
from PyQt5.QtGui import QPixmap, QImage, QFont
from PyQt5.QtCore import Qt, QThread, pyqtSignal
import yt_dlp

# --- 1. 검색 작업을 처리하는 스레드 (멈춤 방지) ---
class SearchThread(QThread):
    data_signal = pyqtSignal(dict) # 메인 UI로 데이터를 보내는 신호
    error_signal = pyqtSignal(str) # 에러 메시지를 보내는 신호

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        ydl_opts = {'quiet': True} # 로그 출력 최소화
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                # 영상 정보 가져오기 (다운로드 X)
                info = ydl.extract_info(self.url, download=False)
                
                # 필요한 정보 추출
                video_data = {
                    'title': info.get('title', '제목 없음'),
                    'thumbnail_url': info.get('thumbnail', ''),
                    'view_count': info.get('view_count', 0),
                    'like_count': info.get('like_count', 0),
                    'url': self.url
                }
                
                # 썸네일 이미지 다운로드 (메모리 상에서 처리)
                if video_data['thumbnail_url']:
                    img_response = requests.get(video_data['thumbnail_url'])
                    video_data['image_bytes'] = img_response.content
                
                self.data_signal.emit(video_data)

        except Exception as e:
            self.error_signal.emit(str(e))

# --- 2. 다운로드 작업을 처리하는 스레드 ---
class DownloadThread(QThread):
    finished_signal = pyqtSignal()
    error_signal = pyqtSignal(str)
    progress_signal = pyqtSignal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        # yt-dlp 옵션 설정
        ydl_opts = {
            'format': 'bestvideo+bestaudio/best', # 최고 화질+음질
            'outtmpl': '%(title)s.%(ext)s',       # 파일명: 제목.확장자
            # 진행 상황을 표시하기 위한 훅(Hook)
            'progress_hooks': [self.my_hook],
        }
        
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([self.url])
            self.finished_signal.emit()
        except Exception as e:
            self.error_signal.emit(str(e))

    def my_hook(self, d):
        if d['status'] == 'downloading':
            p = d.get('_percent_str', '0%').replace('%','')
            self.progress_signal.emit(f"다운로드 중... {p}%")
        elif d['status'] == 'finished':
            self.progress_signal.emit("다운로드 완료! 변환 중...")

# --- 3. 메인 UI 클래스 ---
class YoutubeDownloader(QWidget):
    def __init__(self):
        super().__init__()
        self.initUI()
        self.current_url = ""

    def initUI(self):
        # 윈도우 설정
        self.setWindowTitle('유튜브 다운로더 (By Python)')
        self.setGeometry(300, 300, 500, 600)

        layout = QVBoxLayout()

        # 1. URL 입력창 및 검색 버튼
        hbox_search = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("유튜브 링크를 붙여넣으세요 (Ctrl+V)")
        self.btn_search = QPushButton("조회")
        self.btn_search.clicked.connect(self.start_search)
        
        hbox_search.addWidget(self.url_input)
        hbox_search.addWidget(self.btn_search)
        layout.addLayout(hbox_search)

        # 2. 결과 표시 영역 (썸네일)
        self.lbl_thumbnail = QLabel("썸네일이 여기에 표시됩니다")
        self.lbl_thumbnail.setAlignment(Qt.AlignCenter)
        self.lbl_thumbnail.setMinimumHeight(250)
        self.lbl_thumbnail.setStyleSheet("background-color: #f0f0f0; border: 1px solid #ccc;")
        layout.addWidget(self.lbl_thumbnail)

        # 3. 정보 텍스트 (제목, 조회수 등)
        self.lbl_title = QLabel("-")
        self.lbl_title.setFont(QFont("Arial", 12, QFont.Bold))
        self.lbl_title.setWordWrap(True) # 제목이 길면 줄바꿈
        layout.addWidget(self.lbl_title)

        self.lbl_info = QLabel("조회수: - | 좋아요: -")
        layout.addWidget(self.lbl_info)

        layout.addStretch() # 빈 공간 채우기

        # 4. 상태 메시지 및 다운로드 버튼
        self.lbl_status = QLabel("대기 중...")
        self.lbl_status.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.lbl_status)

        self.btn_download = QPushButton("다운로드 시작")
        self.btn_download.setMinimumHeight(50)
        self.btn_download.setStyleSheet("background-color: #ff0000; color: white; font-weight: bold;")
        self.btn_download.setEnabled(False) # 조회 전에는 비활성화
        self.btn_download.clicked.connect(self.start_download)
        layout.addWidget(self.btn_download)

        self.setLayout(layout)

    # --- 기능 함수들 ---
    def start_search(self):
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "경고", "주소를 입력해주세요.")
            return

        self.lbl_status.setText("정보를 불러오는 중...")
        self.btn_search.setEnabled(False)

        # 검색 스레드 시작
        self.search_thread = SearchThread(url)
        self.search_thread.data_signal.connect(self.update_info)
        self.search_thread.error_signal.connect(self.show_error)
        self.search_thread.start()

    def update_info(self, data):
        self.current_url = data['url']
        
        # 텍스트 정보 업데이트
        self.lbl_title.setText(data['title'])
        views = f"{data['view_count']:,}" if data['view_count'] else "비공개"
        likes = f"{data['like_count']:,}" if data['like_count'] else "비공개"
        self.lbl_info.setText(f"조회수: {views}회 | 좋아요: {likes}개")

        # 썸네일 이미지 업데이트
        if 'image_bytes' in data:
            image = QImage.fromData(data['image_bytes'])
            pixmap = QPixmap.fromImage(image)
            # 라벨 크기에 맞춰 이미지 리사이징
            self.lbl_thumbnail.setPixmap(pixmap.scaled(self.lbl_thumbnail.width(), self.lbl_thumbnail.height(), Qt.KeepAspectRatio))
        
        self.lbl_status.setText("조회 완료")
        self.btn_search.setEnabled(True)
        self.btn_download.setEnabled(True) # 다운로드 버튼 활성화

    def start_download(self):
        self.btn_download.setEnabled(False)
        self.btn_search.setEnabled(False)
        
        # 다운로드 스레드 시작
        self.dl_thread = DownloadThread(self.current_url)
        self.dl_thread.progress_signal.connect(self.update_progress)
        self.dl_thread.finished_signal.connect(self.download_finished)
        self.dl_thread.error_signal.connect(self.show_error)
        self.dl_thread.start()

    def update_progress(self, msg):
        self.lbl_status.setText(msg)

    def download_finished(self):
        self.lbl_status.setText("다운로드 완료!")
        QMessageBox.information(self, "성공", "영상이 저장되었습니다.")
        self.btn_download.setEnabled(True)
        self.btn_search.setEnabled(True)

    def show_error(self, err_msg):
        self.lbl_status.setText("오류 발생")
        QMessageBox.critical(self, "에러", f"작업 중 오류가 발생했습니다:\n{err_msg}")
        self.btn_search.setEnabled(True)
        self.btn_download.setEnabled(True)

if __name__ == '__main__':
    app = QApplication(sys.argv)
    ex = YoutubeDownloader()
    ex.show()
    sys.exit(app.exec_())