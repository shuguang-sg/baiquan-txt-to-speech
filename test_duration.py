import asyncio
import edge_tts
import os
from mutagen.mp3 import MP3

import io
import edge_tts
from mutagen.mp3 import MP3
import asyncio

async def test_ssml_silence():
    ssml = '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US"><break time="2000ms"/></speak>'
    voice = "en-US-GuyNeural"
    
    communicate = edge_tts.Communicate(ssml, voice)
    
    audio_data = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_data.write(chunk["data"])
            
    size = audio_data.tell()
    print(f"Silence Audio Size: {size} bytes")
    
    if size > 0:
        audio_data.seek(0)
        try:
            audio = MP3(fileobj=audio_data)
            print(f"Silence Duration: {audio.info.length} seconds")
        except Exception as e:
            print(f"Error parsing MP3: {e}")

if __name__ == "__main__":
    asyncio.run(test_ssml_silence())
