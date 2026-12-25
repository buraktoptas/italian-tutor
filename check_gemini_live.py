import asyncio
import wave

from google import genai
from google.genai import types

from backend.config import settings


async def main():
    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options={"api_version": "v1beta"},
    )

    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=(
            "Sei un insegnante di italiano. "
            "Parla in modo naturale e amichevole."
        ),
        output_audio_transcription={},
    )

    try:
        async with client.aio.live.connect(
            model=settings.gemini_live_model,
            config=config,
        ) as session:
            print("Gemini Live connection successful")

            await session.send_realtime_input(
                text="Salutami e fammi una domanda in italiano."
            )

            audio = bytearray()

            async for response in session.receive():
                if response.data:
                    audio.extend(response.data)

                if response.server_content:
                    transcription = (
                        response.server_content.output_transcription
                    )

                    if transcription:
                        print(transcription.text, end="", flush=True)

                if response.usage_metadata:
                    print("\n", response.usage_metadata)

            if audio:
                with wave.open("test_reply.wav", "wb") as file:
                    file.setnchannels(1)
                    file.setsampwidth(2)
                    file.setframerate(24000)
                    file.writeframes(audio)

                print("\nAudio saved: test_reply.wav")
            else:
                print("\nNo audio received")

    finally:
        await client.aio.aclose()


if __name__ == "__main__":
    asyncio.run(main())