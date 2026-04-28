import ftplib
import io
import re

class FTPManager:
    def __init__(self):
        self.ftp = None

    def connect(self, host, port, user, passwd):
        try:
            # 포트 번호가 비어있거나 유효하지 않을 경우 기본값 21 사용
            try:
                port_int = int(port) if port else 21
            except (ValueError, TypeError):
                port_int = 21

            self.ftp = ftplib.FTP()
            self.ftp.connect(host, port_int, timeout=30)
            self.ftp.login(user, passwd)
            # 패시브 모드 활성화 (방화벽 및 끊김 방지)
            self.ftp.set_pasv(True)
            # ASP 인코딩은 요청에 따라 UTF-8 사용
            self.ftp.encoding = 'utf-8'
            return True, "연결 성공"
        except Exception as e:
            return False, f"FTP 연결 실패: {str(e)}"

    def list_directory(self, path):
        """Returns lists of asp files and directories in the given path."""
        try:
            self.ftp.cwd(path)
            items = []
            self.ftp.retrlines('LIST', items.append)
            
            asp_files = []
            folders = []
            
            for item in items:
                parts = item.split()
                if not parts:
                    continue
                name = parts[-1]
                # Windows FTP Server 혹은 UNIX LIST 형식에 따른 디렉토리 판별
                if item.startswith('d') or '<DIR>' in item:
                    folders.append(name)
                elif name.lower().endswith('.asp'):
                    asp_files.append(name)
                    
            return True, {"asp_files": asp_files, "folders": folders}
        except Exception as e:
            return False, f"디렉토리 조회 실패: {str(e)}"

    def download_file(self, filename):
        try:
            bio = io.BytesIO()
            self.ftp.retrbinary(f'RETR {filename}', bio.write)
            bio.seek(0)
            # UTF-8로 고정
            text = bio.read().decode('utf-8')
            return True, text
        except Exception as e:
            return False, f"파일 다운로드 실패: {str(e)}"

    def disconnect(self):
        if self.ftp:
            try:
                self.ftp.quit()
            except:
                self.ftp.close()
