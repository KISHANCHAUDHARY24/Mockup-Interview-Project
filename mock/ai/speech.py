"""Turns a recorded answer into text on the server, for browsers without live speech-to-text."""
import io
import logging

import speech_recognition as sr
from pydub import AudioSegment

logger = logging.getLogger(__name__)


def transcribe_audio(audio_file):
    """Convert a WebM (or, from Safari, MP4) upload to WAV (pydub + FFmpeg) and transcribe it. Returns '' on failure."""
    try:
        logger.info("Processing audio file: %s, size: %s bytes", audio_file.name, audio_file.size)
        audio_format = 'mp4' if str(audio_file.name).lower().endswith(('.mp4', '.m4a')) else 'webm'
        audio_segment = AudioSegment.from_file(io.BytesIO(audio_file.read()), format=audio_format)
        wav_io = io.BytesIO()
        audio_segment.export(wav_io, format="wav")
        wav_io.seek(0)
        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_io) as source:
            audio_data = recognizer.record(source)
        transcript = recognizer.recognize_google(audio_data)
        logger.info("Audio transcript: %s...", transcript[:100])
        return transcript
    except sr.UnknownValueError:
        logger.error("Audio transcription failed: speech was not understood")
    except sr.RequestError as e:
        logger.error("Audio transcription failed: request error from Google Speech API; %s", e)
    except Exception as e:
        logger.error("Audio transcription failed: %s", e)
    return ''
