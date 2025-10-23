import asyncio
import os

from core_ai.llm.bedrock import BedrockLLM
from core_ai.llm.base_llm import LLMRequest

async def main():
    llm = BedrockLLM(
        config={
            "model": "anthropic.claude-3-sonnet-20240229-v1:0",
            "region_name": "us-east-1",
            "aws_access_key_id": os.getenv("AWS_ACCESS_KEY_ID"),
            "aws_secret_access_key": os.getenv("AWS_SECRET_ACCESS_KEY"),
            "aws_session_token": os.getenv("AWS_SESSION_TOKEN"),
        }
    )
    req = LLMRequest(prompt="Hello, how are you?")
    answer = await llm.generate(req)
    print(answer.content)

if __name__ == "__main__":
    asyncio.run(main())