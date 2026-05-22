import openai

class BaseAgent:
    def __init__(self, name, instructions):
        self.name = name
        self.instructions = instructions
        # 使用自定义API Key和Base URL
        self.client = openai.OpenAI(
            api_key="sk-SBLzFHpMnq3nQOdjnbOeurgEC7n08ngyVWKaDMR4zMKnJFyv",
            base_url="https://api.bianxie.ai/v1"
        )

    def run(self, user_input):
        messages = [
            {"role": "system", "content": self.instructions},
            {"role": "user", "content": user_input}
        ]
        response = self.client.chat.completions.create(
            model="claude-3-5-sonnet-latest",
            messages=messages
        )
        return response.choices[0].message.content 