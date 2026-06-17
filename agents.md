# Project Agent Harness Guide (`agents.md`)

이 프로젝트는 대용량 Zoom 화의 녹화 비디오 파일에서 음성을 추출하고, 로컬 Whisper 모델을 사용해 한국어 텍스트(STT)로 변환하는 자동화 에이전트 시스템입니다. 향후 동일한 작업을 수행하는 AI 에이전트나 시스템이 환경을 이해하고 실행할 수 있도록 하네스 엔지니어링(Harness Engineering) 기법을 기반으로 설계 및 환경 바인딩 정보를 제공합니다.

---

## 1. 프로젝트 폴더 구조 (Directory Harness)

```text
stt/
├── temp_Screen_Recording_*.wav                 # [자동 생성/삭제] 임시 오디오 파일
│
├── videos/                                     # [NEW] 입력 비디오 폴더 (여기에 영상을 넣습니다)
│   ├── Screen_Recording_20260515_223457_Zoom_1.mp4
│   ├── Screen_Recording_20260515_223457_Zoom_2.mp4
│   └── Screen_Recording_20260515_223457_Zoom_3.mp4
│
├── src/
│   └── transcribe.py                           # STT 실행 엔진 소스코드
│
├── results/
│   └── result.md                               # 최종 텍스트 추출 결과물
│
├── ffmpeg-8.1.1-essentials_build/              # 로컬 FFmpeg 바이너리 폴더
│   └── bin/
│       ├── ffmpeg.exe
│       └── ffprobe.exe
│
├── ffmpeg-release-essentials.zip               # FFmpeg 설치 zip 파일 (백업용)
└── agents.md                                   # 본 프로젝트 하네스 설계 가이드
```

---

## 2. 하네스 환경 및 도구 바인딩 (Environment & Tool Harness)

실행 에이전트가 정상적으로 작동하기 위해 필요한 시스템과 소프트웨어 바인딩 정의입니다.

### Python 실행 환경
- **Python 경로**: `C:\Users\ahnhw131\AppData\Local\Programs\Python\Python313\python.exe`
- **의존성 라이브러리**:
  - `moviepy (v2.2.1)`: 비디오 파일에서 오디오 스트림 분리 및 WAV 내보내기용.
  - `openai-whisper`: 로컬 Whisper 음성인식 신경망 구동용.

### 로컬 도구 바인딩 (FFmpeg Harness)
- **위치**: `D:\Users\ahnhw131\gemini\antigravity\stt\ffmpeg-8.1.1-essentials_build\bin`
- **작동 기법**: Whisper 및 MoviePy는 내부적으로 시스템 명령어로 `ffmpeg`를 호출합니다. 스크립트 실행 시 로컬 FFmpeg의 `bin` 절대 경로를 프로세스 환경 변수 `PATH` (`os.environ["PATH"]`) 최상단에 주입(Prepend)하여, 전역 환경을 오염시키지 않고 완전히 격리된 샌드박스 형태로 작동하도록 하네스를 구성했습니다.

### 네트워크 및 보안 예외 (SSL Bypass)
- **이슈**: 회사/프록시망에서 Whisper 모델 다운로드 시 SSL 인증서 에러가 발생할 수 있습니다.
- **하네스 바인딩**: 스크립트 내부에서 `ssl._create_default_https_context = ssl._create_unverified_context`를 명시하여 모델 다운로드에 필요한 HTTPS 인증서 검증을 우회합니다.

---

## 3. 협업 에이전트 역할 정의 (Agent Roles)

STT 프로세스는 3가지 하위 작업 에이전트(혹은 프로세스 모듈)의 파이프라인으로 나뉩니다.

```mermaid
graph TD
    A[Video Source] --> B[AudioExtractor Agent]
    B -->|PCM WAV| C[WhisperTranscriber Agent]
    C -->|Metadata & Segments| D[MarkdownReporter Agent]
    D --> E[results/result.md]
```

### 1. AudioExtractor 에이전트 (오디오 추출)
- **역할**: 미디어 컨테이너(MP4)를 파싱하여 고음질 오디오 트랙을 추출합니다.
- **도구**: `moviepy.VideoFileClip.audio`
- **제약 사항**: MoviePy v2 버전의 API 명세를 따르며, 구버전에서 사용되던 `verbose` 매개변수는 제외하고 `logger=None`을 주입하여 가볍게 오디오를 추출합니다. 코덱은 무손실 `pcm_s16le`를 사용해 WAV로 추출합니다.

### 2. WhisperTranscriber 에이전트 (음성 인식)
- **역할**: 로컬 모델을 사용해 WAV 음성을 텍스트로 고속 해독합니다.
- **도구**: `openai-whisper`
- **프로필 설정**: 
  - **Model**: `base` (속도와 한국어 정확도의 적정 균형 제공)
  - **Device**: CPU 전용 (`nvidia-smi`를 사용할 수 없는 하드웨어 환경 대비)
  - **Language**: `ko` (언어 자동 감지 단계를 생략하여 처리 시간 단축 및 감지 오류 예방)

### 3. MarkdownReporter 에이전트 (보고서 구조화)
- **역할**: 텍스트 조각(Segments)과 정확한 초(second) 단위의 타임스탬프 정보를 테이블 형태로 매핑해 가독성이 높은 마크다운 형식으로 작성합니다.
- **결과 포맷**:
  ```markdown
  ## [영상 번호]. [영상 이름]
  - 소요 시간 정보
  ### 전체 텍스트 요약
  [전체 줄글 텍스트]
  ### 시간대별 상세 텍스트
  | 시간 | 대화 내용 |
  | :--- | :--- |
  | HH:MM:SS | 대사 내용 |
  ```

---

## 4. 실행 및 유지 관리 플레이북 (Execution Playbook)

향후 동일 비디오 혹은 신규 비디오 배치 작업을 반복할 때의 가이드입니다.

### 단계 1: 입력 파일 배치
- 비디오 폴더(`d:\Users\ahnhw131\gemini\antigravity\stt\videos`)에 변환하고자 하는 비디오 파일을 배치합니다.
- 스크립트 실행 시 `videos` 폴더 내에 지원되는 형식(`.mp4`, `.mkv`, `.avi`, `.mov`, `.flv`)의 영상 파일들을 자동으로 탐색하여 변환 대상을 구성합니다. 별도로 파일명을 하드코딩하여 스크립트를 수정할 필요가 없습니다.

### 단계 2: 에이전트 실행 명령어
루트 폴더 경로에서 아래의 PowerShell 명령어로 에이전트를 트리거합니다:
```powershell
& "C:\Users\ahnhw131\AppData\Local\Programs\Python\Python313\python.exe" -u src/transcribe.py
```
*(실시간 로그를 버퍼링 없이 모니터링하기 위해 `-u` 옵션을 필수적으로 사용합니다.)*

### 단계 3: 결과물 확인
변환이 완료되면 결과는 [results/result.md](file:///d:/Users/ahnhw131/gemini/antigravity/stt/results/result.md)에 기록되며, 영상 처리 도중 생성되었던 `temp_*.wav` 임시 파일들은 프로세스가 종료될 때 가비지 컬렉션(삭제)됩니다.
