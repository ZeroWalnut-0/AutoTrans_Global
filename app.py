import streamlit as st
import os
from dotenv import load_dotenv
from ftp_manager import FTPManager
from document_parser import parse_hwpx, parse_docx, extract_asp_targets
from ai_matcher import AIMatcher
from deploy_manager import determine_folder_name, deploy
import re

load_dotenv()

# --- [사용자 수정 위치] ---

# 1. 파일 목록에서 아예 보이지 않게 할 '파일명' 키워드 (예: "header", "config")
# 확장자 없이 이름만 적어도 되고, ".bak" 처럼 확장자를 적어도 됩니다.
EXCLUDE_FILE_LIST = [
    "Agree.asp", "Agree_SK.asp", "Area_JSON.asp", "Check_Tel.asp", "checkMDB.asp",
    "DataLoad.asp", "Gift_kakao.asp", "Gift_List.asp", "Gift_Re.asp", "Gift_Re_Pro.asp",
    "GiftLib.asp", "Gong.asp", "Index.asp", "Login.asp", "login_process.asp",
    "map.asp", "Media_Out.asp", "Page.asp", "PSurvey.asp", "Quota_Out.asp",
    "Radio_Page.asp", "SendGift.asp", "SStatus.asp", "Survey.asp", "Survey_Close.asp",
    "Survey_End.asp", "Survey_Error.asp", "Survey_Out.asp", "Survey_OutBound_Sender.asp",
    "Survey_Prev_Response.asp", "Survey_Wait.asp", "TEST_Survey_Out.asp", "TMovie.asp",
    "TMovie_Bak.asp", "URLError.asp", "Video_Page.asp", "Vimeo_Video.asp", "Youtube_Media.asp",
    "check_status.asp", "Language.asp"
]

# 2. 파일 안의 내용 중 AI 변환 대상에서 제외할 '문항 키워드'
EXCLUDE_LIST = [
    "테스트문항",
    "예시제외문구"
]

st.set_page_config(page_title="설문 ASP 다국어 변환", layout="wide")

if 'ftp' not in st.session_state:
    st.session_state.ftp = FTPManager()
if 'ftp_connected' not in st.session_state:
    st.session_state.ftp_connected = False
if 'current_path' not in st.session_state:
    st.session_state.current_path = '/'
if 'asp_files' not in st.session_state:
    st.session_state.asp_files = []
if 'selected_files' not in st.session_state:
    st.session_state.selected_files = []

# --- Sidebar: 접속 정보 ---
st.sidebar.title("⚙️ 설정")
st.sidebar.subheader("FTP 접속 정보")
ftp_ip = st.sidebar.text_input("IP", os.getenv("FTP_IP", "127.0.0.1"))
ftp_port = st.sidebar.text_input("Port", os.getenv("FTP_PORT", "21"))
ftp_user = st.sidebar.text_input("ID", os.getenv("FTP_USER", ""))
ftp_pw = st.sidebar.text_input("Password", os.getenv("FTP_PW", ""), type="password")

st.sidebar.subheader("AI API 설정")
api_type = st.sidebar.selectbox("API 선택", ["Gemini", "OpenAI"])
api_key = st.sidebar.text_input("API Key", os.getenv(f"{api_type.upper()}_API_KEY", ""), type="password")

if st.sidebar.button("FTP 연결"):
    success, msg = st.session_state.ftp.connect(ftp_ip, ftp_port, ftp_user, ftp_pw)
    if success:
        st.session_state.ftp_connected = True
        st.sidebar.success(msg)
    else:
        st.session_state.ftp_connected = False
        st.sidebar.error(msg)

if st.sidebar.button("연결 해제") and st.session_state.ftp_connected:
    st.session_state.ftp.disconnect()
    st.session_state.ftp_connected = False
    st.sidebar.info("연결 해제됨")

# --- Main UI ---
st.title("🌐 다국어 설문 ASP 자동 변환 및 배포")

if not st.session_state.ftp_connected:
    st.info("좌측 사이드바에서 FTP에 먼저 연결해 주세요.")
else:
    # 1. 경로 탐색
    st.subheader("1. 원본 ASP 파일 선택")
    col1, col2 = st.columns([3, 1])
    with col1:
        path_input = st.text_input("FTP 경로", st.session_state.current_path)
    with col2:
        st.write("")
        st.write("")
        if st.button("조회"):
            success, result = st.session_state.ftp.list_directory(path_input)
            if success:
                st.session_state.current_path = path_input
                st.session_state.asp_files = result["asp_files"]
                st.success("디렉토리 조회 성공")
            else:
                st.error(result)

    # 1.5 파일 선택 (체크박스 방식)
    st.write("---")
    st.subheader("1-2. 타겟 ASP 파일 선택")
    
    selected_asps = []
    if st.session_state.asp_files:
        # 검색 필터 제거 (사용자 요청)
        raw_filtered = [
            f for f in st.session_state.asp_files 
            if not any(ex in f for ex in EXCLUDE_FILE_LIST if ex.strip())
        ]
        
        # --- 커스텀 정렬 로직 ---
        def natural_sort_key(s):
            return [int(text) if text.isdigit() else text.lower() for text in re.split(r'(\d+)', s)]

        def sort_priority(f):
            f_up = f.upper()
            if f_up.startswith("SQ"):
                priority = 0
            elif f_up.startswith("DQ"):
                priority = 2
            else:
                priority = 1
            return (priority, natural_sort_key(f))

        filtered_files = sorted(raw_filtered, key=sort_priority)
        
        col_btn1, col_btn2, _ = st.columns([1, 1, 4])
        with col_btn1:
            if st.button("전체 선택"):
                # 각 체크박스의 key 상태를 직접 변경
                for f in filtered_files:
                    st.session_state[f"cb_{f}"] = True
                st.session_state.selected_files = filtered_files
                st.rerun()
        with col_btn2:
            if st.button("선택 해제"):
                # 각 체크박스의 key 상태를 직접 변경
                for f in filtered_files:
                    st.session_state[f"cb_{f}"] = False
                st.session_state.selected_files = []
                st.rerun()
        
        # 파일 목록 표시 (4열 병렬 배치 - 열 기준 정렬)
        selected_asps = []
        num_files = len(filtered_files)
        num_cols = 4
        # 한 열에 들어갈 파일 개수 계산
        files_per_col = (num_files + num_cols - 1) // num_cols
        
        with st.container(height=400, border=True):
            cols = st.columns(num_cols)
            for c in range(num_cols):
                with cols[c]:
                    start_idx = c * files_per_col
                    end_idx = min(start_idx + files_per_col, num_files)
                    for i in range(start_idx, end_idx):
                        asp_file = filtered_files[i]
                        # 체크박스 상태 확인 (기존 선택 여부 유지)
                        if st.checkbox(asp_file, key=f"cb_{asp_file}"):
                            selected_asps.append(asp_file)
        
        # 최종 선택된 파일 목록 업데이트
        st.session_state.selected_files = selected_asps
    else:
        st.info("파일 조회를 먼저 해주세요.")

    # 2. 번역 파일 업로드
    st.subheader("2. 번역 파일 업로드 (HWPX / DOCX)")
    uploaded_file = st.file_uploader("파일 선택", type=["hwpx", "docx"])

    # 3. 배포 설정
    st.subheader("3. 배포 설정")
    target_folder = st.text_input("배포 폴더명", placeholder="미입력시 LocX 자동 넘버링")

    # 4. 실행
    if st.button("🚀 변환 및 배포 실행", type="primary"):
        if not api_key:
            st.error("API Key를 입력해주세요.")
            st.stop()
        if not selected_asps:
            st.error("ASP 파일을 하나 이상 선택해주세요.")
            st.stop()
        if not uploaded_file:
            st.error("번역본 파일을 업로드해주세요.")
            st.stop()
            
        progress = st.progress(0, text="작업 준비 중...")
        
        # Step 1: Parse Document (한 번만 수행)
        progress.progress(10, text="번역본 문서 분석 중...")
        file_bytes = uploaded_file.read()
        if uploaded_file.name.endswith('.hwpx'):
            suc, trans_texts = parse_hwpx(file_bytes)
        else:
            suc, trans_texts = parse_docx(file_bytes)
            
        if not suc:
            st.error(trans_texts); st.stop()

        # 배포 폴더 결정 (한 번만 수행)
        folder_name = determine_folder_name(st.session_state.ftp, st.session_state.current_path, target_folder)
        
        matcher = AIMatcher(api_key, api_type.lower())
        success_count = 0
        
        # Step 2: 각 파일별로 루프 실행
        total_files = len(selected_asps)
        for i, asp_filename in enumerate(selected_asps):
            # 10% ~ 100% 구간을 파일 개수만큼 나누어 할당
            file_progress_base = 10 + int((i / total_files) * 90)
            st.info(f"📄 {asp_filename} 작업 시작...")
            
            # Download
            progress.progress(min(file_progress_base + 5, 100), text=f"[{asp_filename}] 다운로드 중...")
            suc, asp_text = st.session_state.ftp.download_file(asp_filename)
            if not suc:
                st.error(f"{asp_filename} 다운로드 실패: {asp_text}")
                continue
                
            # Extract Targets
            suc, asp_targets = extract_asp_targets(asp_text)
            if not suc:
                st.error(f"{asp_filename} 타겟 추출 실패: {asp_targets}")
                continue
            
            # --- 제외 리스트 필터링 ---
            filtered_targets = []
            excluded_count = 0
            for target in asp_targets:
                # EXCLUDE_LIST의 어떤 항목이라도 content에 포함되어 있으면 제외
                if any(ex in target['content'] for ex in EXCLUDE_LIST if ex.strip()):
                    excluded_count += 1
                else:
                    filtered_targets.append(target)
            
            if excluded_count > 0:
                st.caption(f"  (필터링: {excluded_count}개 문항 제외됨)")
                
            # AI Matching & Replace
            progress.progress(min(file_progress_base + 15, 100), text=f"[{asp_filename}] AI 매칭 및 치환 중...")
            suc, new_asp_text = matcher.match_and_replace(filtered_targets, trans_texts, asp_text)
            if not suc:
                st.error(f"{asp_filename} AI 치환 실패: {new_asp_text}")
                continue
                
            # Deploy
            progress.progress(min(file_progress_base + 25, 100), text=f"[{asp_filename}] FTP 배포 중...")
            suc, msg = deploy(st.session_state.ftp, folder_name, asp_filename, new_asp_text)
            
            if suc:
                success_count += 1
                st.write(f"✅ {asp_filename} 완료")
            else:
                st.error(f"{asp_filename} 배포 실패: {msg}")

        if success_count > 0:
            progress.progress(100, text="모든 작업 완료!")
            st.success(f"✅ 총 {success_count}개의 파일이 성공적으로 배포되었습니다.\n\n배포 경로: {st.session_state.current_path}/{folder_name}/")
