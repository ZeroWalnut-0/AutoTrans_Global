import json
try:
    import google.genai as genai
except ImportError:
    from google import genai
from openai import OpenAI

class AIMatcher:
    def __init__(self, api_key, model_type="gemini"):
        self.model_type = model_type.lower()
        if self.model_type == "gemini":
            # 최신 google-genai 클라이언트 생성
            self.client = genai.Client(api_key=api_key.strip())
        else:
            self.openai_client = OpenAI(api_key=api_key.strip())

    def match_and_replace(self, asp_targets, foreign_texts, full_asp_text):
            """ASP 원본 타겟의 알맹이(content)만 AI로 매칭 후 파이썬에서 최종 코드 조립"""
            
            system_prompt = """
                    당신은 다국어 설문조사 텍스트 매칭 및 번역 전문가입니다.
                    주어진 <원본_텍스트_리스트>의 각 항목을 <번역_데이터>를 참고하여 해당 외국어로 정확하게 치환하세요.
                    
                    [치환 전략 및 엄격한 제약사항]
                    1. 번역 데이터 최우선 적용 (필수): <번역_데이터>에 존재하는 문구를 가장 먼저 찾아 매칭하세요.
                    2. 설문 보기(예/아니오 등) 엄격한 맵핑: '1∮예∑2∮아니오'와 같은 보기 항목을 번역할 때는 임의로 사전적 번역(예: ไม่)을 하지 마세요. 반드시 <번역_데이터> 내의 객관식 보기 문구(예: '① ใช่ ,② ไม่มี')를 찾아 그 단어 그대로('ใช่', 'ไม่มี') 치환해야 합니다.
                    3. 문맥 기반 최소 번역: <번역_데이터>를 샅샅이 뒤져도 대응되는 문구를 도저히 찾을 수 없는 단어에 한해서만, 제공된 문서의 어투(단어 선택 방식)를 최대한 반영하여 직접 번역하세요.
                    4. 특수 기호 및 태그 보존: '∑', '∮', '*OTHER', '<BR>' 등 모든 제어 기호와 HTML 태그는 원본 위치와 개수 그대로 100% 유지해야 합니다.
                    
                    [출력 형식]
                    마크다운 코드 블록(```json 등) 없이 오직 순수한 JSON 텍스트만 출력해야 합니다.

                    형식:
                    {
                    "results": [
                        { 
                        "id": 0, 
                        "translated_text": "번역된 텍스트 내용" 
                        }
                    ]
                    }
                    """
            
            # AI 혼동을 막기 위해 ASP 껍데기(ST = ST & 등)를 제거하고 알맹이(content)와 ID만 전달
            target_payload = [{"id": i, "original_text": t['content']} for i, t in enumerate(asp_targets)]
            
            user_prompt = f"""
            <원본_텍스트_리스트>
            {json.dumps(target_payload, ensure_ascii=False, indent=2)}
            
            <번역_데이터>
            {json.dumps(foreign_texts, ensure_ascii=False, indent=2)}
            """

            try:
                if self.model_type == "gemini":
                    # 기존 Gemini API 호출 로직 동일 유지
                    models_to_try = [
                        'gemini-2.5-flash', 
                        'gemini-2.0-flash', 
                        'gemini-flash-latest', 
                        'gemini-pro-latest',
                        'gemini-3.1-pro-preview'
                    ]
                    response = None
                    last_err = None
                    
                    for model_name in models_to_try:
                        try:
                            response = self.client.models.generate_content(
                                model=model_name,
                                contents=system_prompt + "\n\n" + user_prompt
                            )
                            if response:
                                break
                        except Exception as e:
                            last_err = e
                            continue
                    
                    if not response:
                        return False, f"AI 매칭 실패 (Gemini): {str(last_err)}"

                    raw_text = response.text
                else:
                    # 기존 OpenAI API 호출 로직 동일 유지
                    response = self.openai_client.chat.completions.create(
                        model="gpt-4o-mini",
                        response_format={ "type": "json_object" },
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt}
                        ]
                    )
                    raw_text = response.choices[0].message.content
                
                # 마크다운 코드 블록 제거 및 JSON 파싱
                if "```json" in raw_text:
                    result_json = raw_text.split("```json")[1].split("```")[0].strip()
                elif "```" in raw_text:
                    result_json = raw_text.split("```")[1].split("```")[0].strip()
                else:
                    result_json = raw_text.strip()

                parsed = json.loads(result_json)
                translations = parsed.get("results", parsed) if isinstance(parsed, dict) else parsed
                
                new_asp_text = full_asp_text
                
                # AI가 반환한 번역 알맹이를 파이썬에서 다시 ASP 코드로 완벽하게 조립
                for item in translations:
                    idx = item.get("id")
                    trans_text = item.get("translated_text")
                    
                    # ID 기반으로 100% 일치하는 타겟 매핑
                    if idx is not None and trans_text and idx < len(asp_targets):
                        orig_target = asp_targets[idx]
                        
                        # 원본 코드 구조: prefix + 번역된 알맹이 + suffix (" ST = ST & " + 번역문 + " )
                        orig_full_match = orig_target['full_match']
                        new_full_match = orig_target['prefix'] + trans_text + orig_target['suffix']
                        
                        # Python의 replace로 안전하게 치환 (이스케이프 이슈 원천 차단)
                        new_asp_text = new_asp_text.replace(orig_full_match, new_full_match)
                        
                return True, new_asp_text
            except Exception as e:
                return False, f"AI 매칭 및 치환 실패: {str(e)}"