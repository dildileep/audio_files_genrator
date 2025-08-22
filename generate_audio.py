from gtts import gTTS
from pydub import AudioSegment
import os

words = ["hi", "sanjay", "dileep","hellow","rohidas","prabhath","Ragav"]
output_dir = "./audios"
os.makedirs(output_dir, exist_ok=True)

for word in words:
    mp3_path = os.path.join(output_dir, f"{word}.mp3")
    wav_path = os.path.join(output_dir, f"{word}.wav")

    # Step 1: Generate MP3 (temporary)
    tts = gTTS(text=word, lang='en')
    tts.save(mp3_path)
    print(f"Generated temporary MP3 for: {word}")

    # Step 2: Convert MP3 to WAV
    audio = AudioSegment.from_mp3(mp3_path)
    audio.export(wav_path, format="wav")
    print(f"Generated WAV: {wav_path}")

     #Step 3: Remove the temporary MP3 file
    os.remove(mp3_path)
    print(f"Deleted temporary MP3: {mp3_path}")
