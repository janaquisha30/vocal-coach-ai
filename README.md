# Vocal Coach AI

**An AI-Powered Personalized Vocal Training Assistant**

Vocal Coach AI is an AI-powered application designed to help individuals improve their singing abilities through audio analysis, personalized feedback, and guided vocal exercises. By combining speech recognition, machine learning, and audio signal processing, the system evaluates singing performances and provides actionable recommendations based on each user's vocal performance.

## Project Overview

Traditional vocal coaching can be expensive, time-consuming, and inaccessible to some individuals. Vocal Coach AI aims to make vocal training more accessible by allowing users to practice independently and receive AI-assisted feedback at their own pace.

The application serves as a supplementary vocal training tool rather than a replacement for professional vocal instruction.

## Objectives

- Evaluate singing performance through automated audio analysis.
- Identify pitch inaccuracies and rhythm inconsistencies.
- Analyze lyrics and pronunciation through speech recognition.
- Generate personalized vocal feedback and recommendations.
- Suggest vocal exercises based on identified weaknesses.
- Help users monitor their progress across practice sessions.

## Key Features

- **Pitch Accuracy Analysis** – Evaluates how accurately users sing reference notes.
- **Rhythm and Timing Evaluation** – Analyzes timing and rhythmic consistency.
- **Lyrics and Pronunciation Analysis** – Uses speech recognition to assess lyric accuracy and pronunciation.
- **AI-Powered Feedback** – Generates understandable performance insights and improvement suggestions.
- **Personalized Vocal Exercises** – Recommends exercises based on individual performance.
- **Progress Tracking** – Records performance results to help users monitor their development.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core backend and AI development |
| Streamlit | Web framework for the user interface |
| Whisper AI | Automatic speech recognition and lyric transcription |
| Groq API | Fast LLM inference (openai/gpt-oss-20b) |
| Librosa | Audio processing and pitch extraction (PYIN) |
| PyTorch | Machine learning model support |
| Web Audio API | Real-time pitch detection in the browser (YIN algorithm) |
| SQLite | *(Replaced by Streamlit Session State for privacy)* |


## System Workflow

1. **Audio Input** – The user sings through their device's microphone.
2. **Audio Transmission** – WebRTC transmits audio to the backend.
3. **Audio Processing** – Librosa extracts pitch, frequency, tempo, and other musical features.
4. **Speech Recognition** – Whisper AI transcribes lyrics for pronunciation and lyric analysis.
5. **Performance Evaluation** – The system evaluates the extracted features against musical references.
6. **AI Feedback Generation** – Qwen 2.5 interprets the evaluation results and generates personalized recommendations.
7. **Results Presentation** – The application displays performance insights, scores, and suggested vocal exercises.

## Project Structure

```text
vocal-coach-ai/
├── frontend/
├── backend/
├── ai/
│   ├── audio_processing/
│   ├── pitch_analysis/
│   ├── speech_recognition/
│   ├── performance_evaluation/
│   └── feedback_generation/
├── models/
├── tests/
├── docs/
├── README.md
├── requirements.txt
├── .env.example
└── .gitignore
```

## Installation and Setup

**Prerequisites**
- Python 3.10 or later
- Git
- A Groq account and API key
- A compatible microphone and audio input device

**Clone the repository**

```bash
git clone https://github.com/YOUR-USERNAME/vocal-coach-ai.git
cd vocal-coach-ai
```

**Create a virtual environment**

```bash
python -m venv venv
```

**Activate the environment**

Windows:

```bash
venv\Scripts\activate
```

macOS / Linux:

```bash
source venv/bin/activate
```

**Install dependencies**

```bash
pip install -r requirements.txt
```

**Configure environment variables**

Create a `.env` file based on `.env.example` and configure the required API credentials.

Do not commit API keys, access tokens, or other sensitive credentials.

*Additional setup instructions will be provided as the application architecture and implementation are finalized.*

## Development Team

**Project Members**

- Jana Quisha G. Salamatin
- Zia Caira M. Juaiting
- Erin Dayle Fernandez

## Project Status

**Status:** In Development

This project is currently under development. Features, system architecture, and implementation details may evolve throughout the development process.

## Project Purpose

Vocal Coach AI aims to make singing practice more accessible, interactive, and personalized through artificial intelligence and audio analysis.

**Practice. Improve. Find Your Voice.**
