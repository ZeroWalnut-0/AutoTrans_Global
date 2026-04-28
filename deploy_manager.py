import re
import io

def determine_folder_name(ftp_manager, current_path, user_input):
    if user_input and user_input.strip():
        return user_input.strip()
        
    success, items = ftp_manager.list_directory(current_path)
    if not success:
        return "Loc1" # 조회 실패 시 기본값 폴백
        
    folders = items.get("folders", [])
    max_num = 0
    pattern = re.compile(r'^Loc(\d+)$', re.IGNORECASE)
    
    for folder in folders:
        match = pattern.match(folder)
        if match:
            num = int(match.group(1))
            if num > max_num:
                max_num = num
                
    return f"Loc{max_num + 1}"

def deploy(ftp_manager, folder_name, filename, new_asp_text):
    try:
        # 현재 경로에서 목록 확인 (이미 존재하는지)
        success, items = ftp_manager.list_directory(ftp_manager.ftp.pwd())
        if success and folder_name not in items.get("folders", []):
            ftp_manager.ftp.mkd(folder_name)
            
        ftp_manager.ftp.cwd(folder_name)
        
        bio = io.BytesIO(new_asp_text.encode('utf-8'))
        ftp_manager.ftp.storbinary(f'STOR {filename}', bio)
        
        # 부모 디렉토리로 원복
        ftp_manager.ftp.cwd('..')
        return True, "업로드 성공"
    except Exception as e:
        return False, f"업로드 실패: {str(e)}"
