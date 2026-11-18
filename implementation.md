# SOFTWARE IMPLEMENTATION PLAN
## Burmese AI-Powered Accessible Education Platform for Visually Impaired Students

**Project Type:** Web-based AI Education Platform  
**Primary Language:** Burmese (Myanmar)  
**Target Users:** Blind and visually impaired students  
**Development Approach:** Open-source-first, zero-budget MVP  
**Frontend:** React + Vite  
**Backend:** Python + FastAPI  
**Database:** Supabase PostgreSQL + pgvector  

---

# 1. PROJECT OVERVIEW

## 1.1 Project Description

The project aims to develop an AI-powered educational web application that enables blind and visually impaired students, particularly Burmese-speaking students, to access educational resources and study independently through voice interaction.

Students will interact with the platform by speaking Burmese questions. The system will convert speech into text, process the question using an AI model, retrieve relevant educational information when available, generate an answer in Burmese, and convert the answer into spoken audio.

The platform will initially support multiple grade levels and subjects, with the ability to expand its educational content over time.

The application will prioritize accessibility, usability, low operating costs, and support for the Burmese language.

## 1.2 Main Objectives

1. Provide accessible educational resources for visually impaired students.
2. Enable voice-based interaction in Burmese.
3. Convert Burmese speech into text.
4. Use AI to answer educational questions.
5. Convert AI-generated Burmese answers into speech.
6. Support multiple educational levels and subjects.
7. Allow students to study using their existing web browsers.
8. Minimize infrastructure and API expenses through open-source technologies.
9. Provide textbook-based answers using Retrieval-Augmented Generation (RAG).
10. Build an architecture that can scale as the number of students increases.

## 1.3 Core User Experience

The primary user journey:

1. Student opens the website.
2. The website provides an audio introduction and accessible navigation.
3. Student starts a voice session.
4. Student asks an educational question in Burmese.
5. The system captures the audio.
6. Speech-to-Text converts the audio into Burmese text.
7. The backend sends the question to the AI tutor.
8. The AI retrieves relevant educational information if available.
9. The AI generates a Burmese explanation.
10. Text-to-Speech converts the answer into audio.
11. The website plays the answer.
12. Student can interrupt, repeat, or ask another question.

The student should be able to complete this workflow without needing to see or interact with visual elements.

---

# 2. TECHNOLOGY STACK

The project will use an open-source-first architecture. Free cloud services will be used wherever practical.

## 2.1 Frontend

| Technology | Purpose |
|---|---|
| React | Frontend application |
| Vite | Development and build tooling |
| TypeScript | Type safety |
| Tailwind CSS | Styling |
| React Router | Page navigation |
| Web Audio API | Audio recording and processing |
| WebSocket API | Real-time communication |
| MediaRecorder API | Microphone recording |
| ARIA | Screen-reader accessibility |

The frontend must support responsive layouts for Android browsers and desktop browsers.

## 2.2 Backend

| Technology | Purpose |
|---|---|
| Python | Main backend language |
| FastAPI | REST API and WebSocket server |
| Pydantic | Data validation |
| SQLAlchemy | Database ORM |
| Alembic | Database migrations |
| WebSockets | Live communication |
| Pytest | Backend testing |

## 2.3 Database and Storage

| Technology | Purpose |
|---|---|
| Supabase PostgreSQL | Main relational database |
| pgvector | Vector similarity search |
| Supabase Auth | Authentication |
| Supabase Storage | Educational documents, if needed |

## 2.4 Speech-to-Text

**Primary candidate: freococo Myanmar ASR**

Repository: https://huggingface.co/freococo

Requirements:
- Support Burmese speech recognition.
- Use pretrained model weights.
- No additional training required for initial integration.
- Evaluate CPU inference performance.
- Evaluate recognition accuracy with different Burmese speakers.
- Investigate chunked inference for low-latency transcription.

Alternative candidate:
- OpenAI Whisper, self-hosted.

Important implementation note:

The initial model integration should support recorded audio transcription. Do not assume that an existing pretrained model automatically supports streaming inference.

Implement a modular speech recognition interface so that the underlying model can be replaced without changing the frontend or AI tutor.

## 2.5 Text-to-Speech

**Primary candidate: MyanmarTTS**

Repository: https://huggingface.co/freococo

Requirements:
- Generate Burmese speech from Burmese text.
- Evaluate naturalness and pronunciation.
- Measure CPU inference speed.
- Evaluate generated audio quality.
- Support audio playback and replay.

The implementation should use an interchangeable TTS service interface.

Do not assume the model is fast enough for production until it has been benchmarked.

## 2.6 AI Language Model

The AI tutor should initially use an available open-source model or a genuinely free hosted inference option.

Requirements:
- Understand Burmese questions.
- Generate understandable Burmese answers.
- Explain concepts at different educational levels.
- Support follow-up questions.
- Follow textbook context when available.
- Avoid inventing textbook references.

Potential model families to evaluate:
- Qwen
- Llama
- Gemma

Model selection must consider Burmese language quality, hardware requirements, inference availability, and licensing.

For the zero-budget MVP, evaluate free hosted inference first if suitable. Local CPU inference can be considered for lightweight models, but performance may be limited.

A completely free, unrestricted, always-available cloud LLM should not be assumed.

## 2.7 Hosting

| Service | Intended usage |
|---|---|
| Cloudflare Pages | React frontend |
| Render Free or another suitable free host | FastAPI prototype |
| Supabase Free | Database and authentication |
| Hugging Face | Model hosting and experimentation |
| GitHub | Source code and version control |

Free-tier quotas, sleep behavior, storage limits, and model-hosting restrictions must be checked before deployment.

---

# 3. SYSTEM ARCHITECTURE

The application will follow a modular architecture.

## 3.1 High-Level Architecture

React Frontend
- Accessibility interface
- Microphone recording
- Audio playback
- Voice interaction controls
- Student learning interface

↓

FastAPI Backend
- Authentication
- API management
- WebSocket management
- Conversation management
- Speech service orchestration

↓

AI and Speech Services

A. Speech-to-Text Service
- Burmese audio input
- Audio preprocessing
- ASR model inference
- Burmese text output

B. AI Tutor Service
- Question processing
- Educational context management
- Textbook retrieval
- LLM inference
- Answer generation

C. Text-to-Speech Service
- Burmese text input
- Speech generation
- Audio output

↓

Supabase PostgreSQL
- Student information
- Educational content metadata
- Conversation history
- Learning sessions
- Textbook information
- Vector embeddings

## 3.2 Suggested Backend Structure

backend/

    app/
        main.py

        api/
            auth.py
            conversation.py
            speech.py
            subjects.py
            lessons.py

        services/
            speech_to_text.py
            text_to_speech.py
            ai_tutor.py
            textbook_retrieval.py
            audio_processor.py

        models/
            user.py
            subject.py
            textbook.py
            conversation.py
            message.py

        schemas/
            auth.py
            conversation.py
            speech.py

        core/
            config.py
            security.py

        db/
            database.py

        utils/
            audio.py

    tests/
    requirements.txt
    .env.example

## 3.3 Suggested Frontend Structure

frontend/

    src/
        components/
            VoiceControls/
            AudioPlayer/
            AccessibleNavigation/
            Conversation/
            LoadingIndicator/

        pages/
            Home/
            Learning/
            Login/

        hooks/
            useAudioRecorder.ts
            useVoiceSession.ts

        services/
            api.ts
            websocket.ts

        accessibility/
            announcements.ts
            keyboard.ts

        types/
        App.tsx
        main.tsx

---

# 4. DATABASE DESIGN

The database should support multiple educational levels, subjects, textbooks, and student learning sessions.

## 4.1 Main Tables

### users
- id
- email
- password_hash or external_auth_id
- display_name
- created_at

Authentication credentials should be managed securely through Supabase Auth or an equivalent authentication provider.

### student_profiles
- id
- user_id
- preferred_language
- education_level
- accessibility_preferences
- created_at

### grades
- id
- name
- description

Examples:
- Grade 9
- Grade 10
- Grade 11
- Grade 12

### subjects
- id
- grade_id
- name
- description

Examples:
- Mathematics
- Physics
- Chemistry
- Biology
- English

### textbooks
- id
- grade_id
- subject_id
- title
- author
- edition
- file_path
- language
- created_at

### textbook_chunks
- id
- textbook_id
- chapter
- page_number
- content
- embedding

### conversations
- id
- user_id
- title
- created_at

### messages
- id
- conversation_id
- role
- content
- audio_path (optional)
- created_at

### learning_sessions
- id
- user_id
- grade_id
- subject_id
- started_at
- ended_at

## 4.2 Database Design Principles

1. Use UUID primary keys.
2. Add foreign-key constraints.
3. Add indexes for frequently queried columns.
4. Store educational content separately from conversations.
5. Associate retrieved textbook passages with their original sources.
6. Do not store raw voice recordings by default.
7. Apply Row Level Security to protect student information.

---

# 5. PHASE-BY-PHASE IMPLEMENTATION PLAN

# PHASE 1: Project Setup and Accessible Voice Interface

**Goal:** Build the initial accessible web application and establish the frontend/backend communication pipeline.

### 1.1 Project Initialization

Frontend:
- Create a React + Vite + TypeScript project.
- Configure Tailwind CSS.
- Configure React Router.
- Establish reusable components.
- Set up GitHub repository.

Backend:
- Create a Python virtual environment.
- Install FastAPI and required dependencies.
- Create the initial project structure.
- Configure environment variables.
- Set up CORS.

### 1.2 Accessible Interface

Implement:
- Accessible home page.
- Voice session screen.
- Start recording control.
- Stop recording control.
- Audio playback control.
- Repeat audio control.
- Clear session status messages.

Accessibility requirements:
- Semantic HTML.
- Proper ARIA labels.
- Screen-reader announcements.
- Keyboard navigation.
- Visible keyboard focus.
- Large touch targets.
- Responsive design.
- No mouse-only interactions.

### 1.3 Audio Recording

Use:
- MediaRecorder API.
- Web Audio API where necessary.
- Browser microphone permissions.

Requirements:
- Request microphone permission only when needed.
- Record user audio.
- Stop recording.
- Preview audio.
- Send recorded audio to the backend.
- Handle permission denial and unsupported browsers.

### 1.4 Backend Audio Endpoint

Implement:

POST /api/speech/upload

Responsibilities:
- Receive uploaded audio.
- Validate file type and size.
- Temporarily process the audio.
- Return upload status.

### Deliverables

- Working React application.
- Working FastAPI backend.
- Accessible voice interface.
- Audio recording and playback.
- Frontend/backend communication.

### Acceptance Criteria

- Student can navigate the interface using a keyboard.
- Screen readers announce essential controls and status changes.
- Microphone permission handling works.
- Audio can be recorded and played back.
- The website works on Android and desktop browsers.

---

# PHASE 2: Burmese Speech-to-Text Integration

**Goal:** Convert spoken Burmese into accurate Myanmar Unicode text.

### 2.1 Model Evaluation

Evaluate:
- freococo Myanmar ASR.
- Whisper as an alternative.

Test with:
- Different Burmese speakers.
- Male and female voices.
- Different speaking speeds.
- Common educational vocabulary.
- Background noise.
- Different recording devices.

### 2.2 Model Integration

Implement a reusable speech recognition service.

Suggested interface:

SpeechToTextService

    transcribe(audio)
        -> recognized_text

The service should hide model-specific implementation details.

### 2.3 Audio Preprocessing

Implement:
- Audio format validation.
- Sample rate conversion when required.
- Mono conversion when required.
- Audio normalization where appropriate.
- Silence detection.
- Maximum recording duration.

Follow the model's actual input specifications.

### 2.4 Transcription API

Implement:

POST /api/speech/transcribe

Input:
- Audio file.

Output:

    {
        "text": "မြန်မာဘာသာဖြင့် အသိအမှတ်ပြုထားသော စာသား",
        "language": "my",
        "status": "completed"
    }

### 2.5 Initial Real-Time Development

Start with push-to-talk interaction:

1. Student presses the microphone control.
2. Audio recording begins.
3. Student speaks.
4. Student stops speaking.
5. Audio is submitted for transcription.
6. Recognized Burmese text is returned.

After this works, investigate chunk-based transcription.

Do not assume the selected model supports native streaming.

### Deliverables

- Working Burmese ASR integration.
- Speech-to-text API.
- Audio preprocessing.
- Burmese transcription display.
- Recognition evaluation report.

### Acceptance Criteria

- Burmese audio can be converted into Myanmar Unicode text.
- Recognition quality is tested using real speakers.
- Audio errors are handled.
- The model runs within the available CPU and memory limits.

---

# PHASE 3: AI Tutor Integration

**Goal:** Enable students to ask educational questions and receive understandable Burmese answers.

### 3.1 LLM Evaluation

Evaluate available open-source or free hosted models.

Consider:
- Burmese language quality.
- Educational explanation quality.
- Response time.
- Hardware requirements.
- Usage limitations.
- Commercial and research licensing.

### 3.2 AI Tutor Service

Implement:

AITutorService

    generate_answer(
        question,
        grade,
        subject,
        conversation_history
    )

        -> answer

### 3.3 Educational System Prompt

Create a dedicated system prompt.

The AI should:
- Act as a patient educational tutor.
- Communicate primarily in Burmese.
- Explain concepts using simple language.
- Adjust explanations to the student's grade level.
- Provide examples when appropriate.
- Explain difficult concepts step by step.
- Avoid unsupported factual claims.
- Admit when it does not know an answer.
- Avoid pretending to have consulted a textbook when no textbook source was retrieved.

### 3.4 Conversation Management

Implement:
- New conversation.
- Follow-up questions.
- Conversation context.
- Clear conversation.
- Conversation history.

### 3.5 AI API

Implement:

POST /api/ai/ask

Example request:

    {
        "question": "Photosynthesis ဆိုတာ ဘာလဲ။",
        "grade": 10,
        "subject": "Biology",
        "conversation_id": "uuid"
    }

Example response:

    {
        "answer": "Photosynthesis ဆိုတာ အပင်တွေက...",
        "status": "completed"
    }

### Deliverables

- AI tutor service.
- Burmese question-answering.
- Conversation context management.
- Educational response formatting.

### Acceptance Criteria

- Students can submit Burmese questions.
- AI generates understandable Burmese answers.
- Answers reflect the selected grade and subject.
- Follow-up questions preserve relevant context.
- Errors and unavailable model responses are handled.

---

# PHASE 4: Burmese Text-to-Speech Integration

**Goal:** Convert AI-generated Burmese answers into spoken audio.

### 4.1 TTS Model Evaluation

Evaluate MyanmarTTS and other legally usable Burmese speech synthesis models.

Test:
- Burmese pronunciation.
- Naturalness.
- Speaking speed.
- Long sentences.
- Educational terminology.
- CPU inference time.
- Audio output quality.

### 4.2 TTS Service

Implement:

TextToSpeechService

    generate_audio(text)
        -> audio_data

### 4.3 TTS API

Implement:

POST /api/speech/synthesize

Example request:

    {
        "text": "Photosynthesis ဆိုတာ...",
        "language": "my"
    }

Example response:
- Generated audio.
- Audio format.
- Processing status.

### 4.4 Frontend Audio Player

Implement:
- Automatic playback after AI response.
- Pause.
- Resume.
- Repeat.
- Stop.
- Playback status announcements.

### Deliverables

- Burmese TTS integration.
- Audio generation API.
- Accessible audio player.
- Automatic AI answer playback.

### Acceptance Criteria

- AI answers can be converted into Burmese speech.
- Audio can be played and repeated.
- Students can pause and stop playback.
- Generated speech is understandable.
- TTS failures do not crash the learning session.

---

# PHASE 5: Complete Voice-Based Learning Experience

**Goal:** Connect all three AI components into one continuous voice interaction.

### 5.1 Complete Voice Pipeline

Connect:

Microphone
    ↓
Speech-to-Text
    ↓
AI Tutor
    ↓
Text-to-Speech
    ↓
Audio Playback
    ↓
Next Student Question

### 5.2 WebSocket Communication

Implement:

/ws/learning-session

The WebSocket should manage:
- Session initialization.
- Audio input.
- Processing status.
- Transcription results.
- AI response status.
- TTS completion.
- Errors.
- Session termination.

### 5.3 Voice Interaction Improvements

Implement:
- Push-to-talk.
- Automatic recording stop after silence.
- Audio playback interruption.
- Repeat answer.
- Follow-up questions.
- Session recovery.
- Connection error handling.

### 5.4 Real-Time Improvements

Once the basic pipeline is stable:
- Investigate sending audio in chunks.
- Evaluate partial transcription.
- Reduce unnecessary audio conversion.
- Optimize AI response generation.
- Investigate chunked TTS playback.

If the ASR model does not support native streaming, use chunked inference carefully and handle overlapping audio to avoid missing words.

### Deliverables

- Integrated voice learning workflow.
- WebSocket communication.
- Conversation continuity.
- Interrupt and repeat functionality.
- Improved response latency.

### Acceptance Criteria

- Students can complete a conversation using voice.
- Students can ask follow-up questions.
- Students can interrupt audio playback.
- Connection failures are handled gracefully.
- The website remains usable without visual interaction.

---

# PHASE 6: Educational Content and RAG Integration

**Goal:** Enable the AI tutor to answer questions based on Myanmar educational textbooks and learning materials.

### 6.1 Educational Content Management

Organize educational materials by:

- Grade level.
- Subject.
- Textbook.
- Chapter.
- Page.
- Language.

Initial content should use legally obtained and authorized educational materials.

### 6.2 Document Processing

Implement:
- PDF upload.
- PDF text extraction.
- OCR for scanned documents.
- Myanmar Unicode text normalization.
- Chapter and page detection.
- Text cleaning.

### 6.3 Text Chunking

Split educational content into smaller passages.

Each chunk should preserve:
- Textbook ID.
- Grade.
- Subject.
- Chapter.
- Page number.

Avoid splitting important explanations in the middle of a concept.

### 6.4 Embedding Generation

Evaluate a multilingual embedding model that handles Burmese effectively.

Store embeddings in Supabase pgvector.

### 6.5 Retrieval-Augmented Generation

Implement:

TextbookRetrievalService

    retrieve_relevant_content(
        question,
        grade,
        subject
    )

        -> relevant_passages

The retrieval process:

1. Receive student question.
2. Identify grade and subject.
3. Generate query embedding.
4. Search relevant textbook passages.
5. Retrieve relevant content.
6. Provide retrieved content to the LLM.
7. Generate a textbook-grounded answer.
8. Return source information where available.

### 6.6 Source Attribution

Answers should identify:
- Textbook title.
- Chapter.
- Page number.

If relevant information is not found, the AI should clearly indicate that the answer is not verified against the selected textbook.

### Deliverables

- Educational document processing.
- Textbook database.
- Embedding pipeline.
- Vector retrieval.
- Textbook-grounded AI responses.

### Acceptance Criteria

- Multiple grades and subjects can be supported.
- Relevant textbook passages can be retrieved.
- Answers use the retrieved context.
- Sources are accurately identified.
- Missing information is handled honestly.

---

# PHASE 7: Student Accounts and Learning History

**Goal:** Enable students to maintain their own learning progress.

### Features

1. Student registration.
2. Student login.
3. Profile management.
4. Grade selection.
5. Subject selection.
6. Conversation history.
7. Previous question review.
8. Learning session history.
9. Accessibility preferences.

### API Endpoints

Authentication:
- POST /api/auth/register
- POST /api/auth/login
- POST /api/auth/logout

Student:
- GET /api/students/me
- PUT /api/students/me

Learning:
- GET /api/conversations
- GET /api/conversations/{id}
- POST /api/conversations
- DELETE /api/conversations/{id}

### Security Requirements

- Secure authentication.
- Row Level Security.
- Authorization checks.
- Input validation.
- Rate limiting.
- Protection against unauthorized data access.

Do not retain raw voice recordings unless necessary and explicitly authorized.

---

# PHASE 8: Testing, Accessibility, and Optimization

**Goal:** Ensure the platform is usable, reliable, and suitable for real students.

### 8.1 Functional Testing

Test:
- Audio recording.
- Speech recognition.
- AI question answering.
- Textbook retrieval.
- Speech synthesis.
- Conversation management.
- Authentication.

### 8.2 Accessibility Testing

Test using:
- NVDA screen reader.
- TalkBack on Android.
- Keyboard-only navigation.
- Browser zoom.
- Different screen sizes.

### 8.3 Burmese Language Testing

Test:
- Different Burmese accents.
- Different speaking speeds.
- Background noise.
- Educational terminology.
- Long questions.
- Numbers and mathematical expressions.
- Burmese Unicode output.
- Burmese pronunciation.

### 8.4 Performance Testing

Measure:
- Audio upload time.
- ASR processing time.
- LLM response time.
- TTS generation time.
- Total response time.
- Memory usage.
- CPU utilization.

### 8.5 User Testing

Conduct usability tests with actual visually impaired students.

Collect feedback about:
- Navigation difficulty.
- Voice interaction.
- Pronunciation.
- Response speed.
- Explanation quality.
- Overall learning experience.

Prioritize user feedback over visual design preferences.

---

# PHASE 9: Deployment

**Goal:** Deploy the application using free hosting services where possible.

### 9.1 Frontend Deployment

Use Cloudflare Pages.

Steps:
1. Push frontend to GitHub.
2. Connect repository to Cloudflare Pages.
3. Configure build command.
4. Configure environment variables.
5. Deploy the website.
6. Test HTTPS and browser microphone access.

### 9.2 Backend Deployment

Use Render Free or another suitable free service.

Steps:
1. Push backend to GitHub.
2. Configure Python runtime.
3. Configure dependencies.
4. Set environment variables.
5. Configure database connection.
6. Deploy FastAPI.
7. Test API and WebSocket connections.

### 9.3 Database Deployment

Use Supabase.

Steps:
1. Create Supabase project.
2. Configure PostgreSQL.
3. Enable pgvector.
4. Create database tables.
5. Configure authentication.
6. Apply Row Level Security.
7. Configure backups or export procedures appropriate to the available plan.

### 9.4 Production Considerations

- Never expose private API keys in frontend code.
- Use HTTPS.
- Protect WebSocket endpoints.
- Apply request limits.
- Monitor resource usage.
- Monitor free-tier quotas.
- Handle sleeping services.
- Implement graceful service failure messages.

Free hosting is intended for the initial MVP and demonstration. Production availability and concurrent inference capacity must be evaluated separately.

---

# 6. DEVELOPMENT PRIORITIES

Development should follow these priorities:

| Priority | Component | Importance |
|---|---|---|
| 1 | Accessible voice interface | Critical |
| 2 | Burmese speech recognition | Critical |
| 3 | AI tutor | Critical |
| 4 | Burmese speech synthesis | Critical |
| 5 | Complete voice conversation | Critical |
| 6 | Textbook RAG | High |
| 7 | Student accounts | High |
| 8 | Learning history | Medium |
| 9 | Advanced learning analytics | Later |

Do not start implementing every feature simultaneously.

Complete each phase, test it, and then move to the next phase.

---

# 7. IMPORTANT TECHNICAL DECISIONS

## 7.1 No Model Training Initially

The project will use pretrained models.

Do not spend time training a new Burmese ASR or TTS model during the initial development.

Fine-tuning can be considered later if evaluation demonstrates a clear need and suitable data and compute resources become available.

## 7.2 Modular AI Architecture

All AI components must be replaceable.

For example:

SpeechToTextService
- FreococoASR
- WhisperASR
- OtherMyanmarASR

TextToSpeechService
- MyanmarTTS
- OtherBurmeseTTS

AITutorService
- OpenSourceLLM
- HostedLLM

The rest of the application should communicate through stable service interfaces.

## 7.3 No Expensive Infrastructure

The initial implementation must prioritize:
- Free hosting.
- Open-source models.
- CPU-compatible inference.
- Small model sizes.
- Efficient audio processing.
- Minimal database storage.

However, do not sacrifice student privacy, accessibility, or educational accuracy to achieve zero cost.

## 7.4 Accessibility Is a Core Requirement

Accessibility is not a final feature to add after development.

Every phase must be tested from the perspective of a blind student.

---

# 8. RECOMMENDED DEVELOPMENT ORDER

| Phase | Main result |
|---|---|
| Phase 1 | Accessible website and audio recording |
| Phase 2 | Burmese speech-to-text |
| Phase 3 | AI educational tutor |
| Phase 4 | Burmese text-to-speech |
| Phase 5 | Integrated voice-based learning |
| Phase 6 | Textbook-based RAG |
| Phase 7 | Student accounts and history |
| Phase 8 | Accessibility and performance testing |
| Phase 9 | Cloud deployment |

**MVP completion target:** End of Phase 5.

At that point, a student should be able to speak a Burmese question and hear an AI-generated Burmese answer.

Phases 6–9 will turn the initial voice assistant into a more complete educational platform.

---

# 9. DEVELOPMENT WORKFLOW WITH CLAUDE

Claude will be used as a coding assistant during implementation.

Follow this workflow:

1. Provide Claude with this implementation plan.
2. Ask Claude to implement only the current phase.
3. Ask it to explain the proposed architecture before generating major code changes.
4. Review the code and understand the implementation.
5. Run the application locally.
6. Test the implemented features.
7. Fix errors before moving forward.
8. Update the project documentation.
9. Commit working changes to GitHub.
10. Start the next phase only after the current phase meets its acceptance criteria.

Do not ask Claude to generate the entire project in one response.

Use small implementation tasks and maintain a working application throughout development.

## Recommended Claude instruction

"You are acting as a senior full-stack software engineer and technical mentor for this project.

Follow the supplied Software Implementation Plan strictly.

Important development rules:

1. Implement one phase at a time.
2. Do not skip acceptance criteria.
3. Prefer free and open-source technologies.
4. Do not introduce paid APIs without explaining the alternatives and asking for approval.
5. Consider CPU and memory limitations when selecting AI models.
6. Keep AI services modular and replaceable.
7. Prioritize Burmese language support.
8. Follow accessibility best practices for blind users.
9. Explain important implementation decisions.
10. Provide complete, organized code for each implementation task.
11. Include error handling and tests.
12. Do not invent model capabilities or assume that a model supports streaming without verification.
13. Keep the existing project architecture consistent.
14. Update documentation when implementation decisions change.

Before implementing a phase, explain its tasks, dependencies, expected files, and acceptance criteria.

Do not proceed to another phase until the current phase is tested and approved."

---

# 10. PROJECT SUCCESS CRITERIA

The project will be considered successful when:

1. A blind student can independently access the website.
2. The student can interact using a microphone.
3. Burmese speech is converted into understandable Myanmar Unicode text.
4. The AI can answer educational questions in Burmese.
5. AI answers can be converted into understandable Burmese speech.
6. The student can continue the conversation naturally.
7. The platform can support multiple grades and subjects.
8. Textbook-based answers can provide reliable source references.
9. The system can operate within the available free infrastructure during its intended MVP usage.
10. Actual visually impaired students can use the application successfully.

---

# FINAL DEVELOPMENT STRATEGY

The most important goal is not to build the most complicated AI system.

It is to build a useful educational tool that allows blind Burmese-speaking students to learn independently.

Start with a reliable voice interface. Add Burmese speech recognition, connect an AI tutor, and then implement Burmese speech synthesis.

After the complete voice interaction works, introduce textbook-based RAG, student accounts, and more advanced learning features.

**Build accessibility first. Build intelligence second. Expand educational capabilities third.**

This order will help keep the project manageable, affordable, testable, and focused on its actual users.