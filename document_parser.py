import zipfile
import xml.etree.ElementTree as ET
import docx
import re
import io

def parse_hwpx(file_bytes):
    """HWPX 파일에서 텍스트 추출 (유료 라이브러리 미사용)"""
    texts = []
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes), 'r') as zf:
            for filename in zf.namelist():
                if filename.startswith('Contents/section') and filename.endswith('.xml'):
                    xml_content = zf.read(filename)
                    root = ET.fromstring(xml_content)
                    for elem in root.iter():
                        tag_name = elem.tag.split('}', 1)[1] if '}' in elem.tag else elem.tag
                        if tag_name == 't' and elem.text:
                            text = elem.text.strip()
                            if text:
                                texts.append(text)
        return True, texts
    except Exception as e:
        return False, f"HWPX 파싱 실패: {str(e)}"

def parse_docx(file_bytes):
    """DOCX 파일에서 단락 및 표(Table) 내 텍스트 추출"""
    try:
        doc = docx.Document(io.BytesIO(file_bytes))
        texts = []
        
        # 1. 일반 단락 추출
        for p in doc.paragraphs:
            if p.text.strip():
                texts.append(p.text.strip())
                
        # 2. 표(Table) 내부 텍스트 추출 (추가된 핵심 로직)
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for p in cell.paragraphs:
                        if p.text.strip():
                            texts.append(p.text.strip())
                            
        return True, texts
    except Exception as e:
        return False, f"DOCX 파싱 실패: {str(e)}"

def extract_asp_targets(asp_text):
    """ASP에서 QUESTION, CODES, ATT, ST, STB 등 모든 타겟 패턴 추출 (VARS는 절대 제외)"""
    try:
        # 매칭되는 패턴 설명:
        # 1. 변수명 (QUESTION|CODES|ATT|ST|STB|PARTSTR...) -> 기존에 있던 VARS 제거
        # 2. 대입 연산자 (=) 또는 연결 대입 연산자 (= ST &)
        # 3. 따옴표 안의 텍스트 ("...")
        pattern = re.compile(
            r'((?:QUESTION|CODES|ATT|ST|STB|PARTSTR\d*)(?:\(PV\))?\s*=\s*(?:(?:ST|STB|PARTSTR\d*)\s*&\s*)?")(.*?)(?<!\\)(")', 
            re.IGNORECASE
        )
        
        matches = []
        for m in pattern.finditer(asp_text):
            content = m.group(2)
            
            # 빈 문자열이거나 단순히 HTML 태그만 있는 경우는 제외하여 AI 비용 절감 (선택 사항)
            # if not content.strip() or content.strip() in ['<BR>', '<div class=\'row mt-3\'>']: continue
            
            matches.append({
                "prefix": m.group(1),
                "content": content,
                "suffix": m.group(3),
                "full_match": m.group(0)
            })
        return True, matches
    except Exception as e:
        return False, f"ASP 추출 실패: {str(e)}"
