import os
import sys
import time
import ssl
from datetime import datetime
from moviepy import VideoFileClip
import whisper

# SSL 인증서 검증 우회 설정 (인증서 에러 방지)
ssl._create_default_https_context = ssl._create_unverified_context

# 경로 설정: 스크립트 위치를 기준으로 프로젝트 루트 탐색
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)  # src 폴더의 상위 폴더 (프로젝트 루트)

# 로컬 FFmpeg 환경 변수 추가 설정
ffmpeg_bin = os.path.join(project_root, "ffmpeg-8.1.1-essentials_build", "bin")
if os.path.exists(ffmpeg_bin):
    if ffmpeg_bin not in os.environ["PATH"]:
        os.environ["PATH"] = ffmpeg_bin + os.path.pathsep + os.environ["PATH"]
        print(f"[정보] 로컬 FFmpeg 경로 설정됨: {ffmpeg_bin}")
else:
    print("[경고] 로컬 FFmpeg 폴더를 찾을 수 없습니다. 시스템 FFmpeg를 시도합니다.")

def format_seconds(seconds):
    """초 단위를 HH:MM:SS 형태로 포맷팅합니다."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    return f"{h:02d}:{m:02d}:{s:02d}"

def transcribe_videos():
    videos_dir = os.path.join(project_root, "videos")
    os.makedirs(videos_dir, exist_ok=True)
    
    # videos 폴더 내의 비디오 파일 자동 탐색
    supported_extensions = ('.mp4', '.mkv', '.avi', '.mov', '.flv')
    existing_videos = []
    
    if os.path.exists(videos_dir):
        existing_videos = sorted([
            os.path.join(videos_dir, f) for f in os.listdir(videos_dir)
            if f.lower().endswith(supported_extensions)
        ])
        
    # 만약 videos 폴더가 비어있다면, 기존 루트 폴더에 있는 기본 파일들을 폴백(Fallback)으로 탐색
    if not existing_videos:
        fallback_filenames = [
            "Screen_Recording_20260515_223457_Zoom_1.mp4",
            "Screen_Recording_20260515_223457_Zoom_2.mp4",
            "Screen_Recording_20260515_223457_Zoom_3.mp4"
        ]
        for filename in fallback_filenames:
            root_path = os.path.join(project_root, filename)
            if os.path.exists(root_path):
                existing_videos.append(root_path)
                
    if not existing_videos:
        print(f"[에러] '{videos_dir}' 폴더 또는 프로젝트 루트 폴더에 변환할 비디오 파일이 존재하지 않습니다.")
        return
        
    print(f"[시작] 총 {len(existing_videos)}개의 파일의 텍스트 추출을 시작합니다.")
    
    # Whisper 모델 로드 (CPU 실행이므로 base 사용, 한국어 지원)
    print("[정보] Whisper 모델('base')을 로드하고 있습니다... (처음 실행 시 다운로드 시간이 걸릴 수 있습니다)")
    try:
        model = whisper.load_model("base")
        print("[완료] Whisper 모델 로드 성공!")
    except Exception as e:
        print(f"[에러] Whisper 모델 로드 실패: {e}")
        return

    # 결과 폴더 생성 (없을 경우)
    results_dir = os.path.join(project_root, "results")
    os.makedirs(results_dir, exist_ok=True)
    result_file_path = os.path.join(results_dir, "result.md")

    # result.md 생성/초기화 및 공통 헤더 추가
    with open(result_file_path, "w", encoding="utf-8") as f:
        f.write("# Zoom 회의 녹화본 텍스트 추출 결과\n\n")
        f.write(f"- 생성 일시: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"- 사용 모델: OpenAI Whisper (base)\n\n")
        f.write("---\n\n")

    for i, video_path in enumerate(existing_videos, 1):
        video_file = os.path.basename(video_path)
        print(f"\n==================================================")
        print(f"[{i}/{len(existing_videos)}] 작업 중: {video_file}")
        print(f"==================================================")
        
        base_name = os.path.splitext(video_file)[0]
        # 임시 WAV 파일은 프로젝트 루트 폴더에 생성
        temp_wav_path = os.path.join(project_root, f"temp_{base_name}.wav")
        
        # Step 1: 오디오 추출
        print(f"[단계 1] {video_file}에서 오디오 추출 중...")
        start_time = time.time()
        try:
            clip = VideoFileClip(video_path)
            if clip.audio is not None:
                clip.audio.write_audiofile(
                    temp_wav_path, 
                    codec='pcm_s16le', 
                    logger=None
                )
                clip.close()
                audio_extract_time = time.time() - start_time
                print(f"[완료] 오디오 추출 완료 ({audio_extract_time:.1f}초 소요) -> {temp_wav_path}")
            else:
                print(f"[실패] 오디오 트랙이 존재하지 않습니다: {video_file}")
                clip.close()
                continue
        except Exception as e:
            print(f"[실패] 오디오 추출 오류: {e}")
            if 'clip' in locals():
                clip.close()
            continue

        # Step 2: Whisper STT 변환
        print(f"[단계 2] Whisper를 통한 텍스트 변환 시작... (시간이 다소 소요될 수 있습니다)")
        stt_start_time = time.time()
        try:
            result = model.transcribe(temp_wav_path, language="ko", verbose=False)
            stt_time = time.time() - stt_start_time
            print(f"[완료] 텍스트 변환 완료 ({stt_time:.1f}초 소요)")
            
            # Step 3: 결과 저장
            print(f"[단계 3] 결과를 {result_file_path}에 기록 중...")
            with open(result_file_path, "a", encoding="utf-8") as f:
                f.write(f"## {i}. {video_file}\n\n")
                f.write(f"- 오디오 추출 소요 시간: {audio_extract_time:.1f}초\n")
                f.write(f"- STT 변환 소요 시간: {stt_time:.1f}초\n\n")
                
                f.write("### 전체 텍스트 요약\n\n")
                f.write(f"{result['text']}\n\n")
                
                f.write("### 시간대별 상세 텍스트\n\n")
                f.write("| 시간 | 대화 내용 |\n")
                f.write("| :--- | :--- |\n")
                
                for segment in result.get('segments', []):
                    start_str = format_seconds(segment['start'])
                    text = segment['text'].strip()
                    if text:
                        f.write(f"| {start_str} | {text} |\n")
                
                f.write("\n---\n\n")
            print(f"[완료] 기록 완료!")
            
        except Exception as e:
            print(f"[실패] STT 변환 중 오류 발생: {e}")
        finally:
            # Step 4: 임시 파일 삭제
            if os.path.exists(temp_wav_path):
                print(f"[단계 4] 임시 오디오 파일 삭제 중: {temp_wav_path}")
                try:
                    os.remove(temp_wav_path)
                    print("[완료] 임시 파일 삭제 완료")
                except Exception as e:
                    print(f"[경고] 임시 파일 삭제 실패: {e}")

    print("\n==================================================")
    print(f"[최종 완료] 모든 작업이 완료되었습니다. 결과 파일: {result_file_path}")
    print("==================================================")

if __name__ == "__main__":
    transcribe_videos()
