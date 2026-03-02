import asyncio
import edge_tts
import re

async def test_punctuation():
    text = "Hello, World! ♪ This is a test with special symbol: @ # $ % ^ & * ( )"
    voice = "en-US-GuyNeural"
    
    communicate = edge_tts.Communicate(text, voice)
    submaker = edge_tts.SubMaker()
    
    print("--- Testing SubMaker with both boundaries ---")
    submaker = edge_tts.SubMaker()
    
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            pass
        elif chunk["type"] == "WordBoundary":
            print(f"WordBoundary: '{chunk.get('text', '')}'")
            submaker.feed(chunk)
        elif chunk["type"] == "SentenceBoundary":
            print(f"SentenceBoundary: '{chunk.get('text', '')}'")
            submaker.feed(chunk)

    print("\nGenerated SRT:")
    print(submaker.get_srt())

if __name__ == "__main__":
    asyncio.run(test_punctuation())
