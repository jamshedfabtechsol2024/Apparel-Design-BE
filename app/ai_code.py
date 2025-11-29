from openai import OpenAI
import os
import time
from dotenv import load_dotenv
load_dotenv()


class Image:

    def image(self, prompt, max_retries=5, wait_seconds=5):

        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

        last_exception = None

        for attempt in range(max_retries):
            try: 

                response = client.responses.create(
                    model="gpt-4.1",  
                    input=prompt,
                    tools=[{"type": "image_generation"}],
                )

                image_data = [
                    output.result for output in response.output if output.type == "image_generation_call"
                ]

                if image_data:
                    return {
                        "status": "success",
                        "result": image_data[0]
                    }
                
                else:
                    text_output = response.output[0].content[0].text

                    return {
                        "status": "error",
                        "result": "Something went wrong, please try again.",
                    }
                
            except Exception as e:
                last_exception = e
                time.sleep(wait_seconds)      

        return {
            "status": "error",
            "result": f"All retries failed. Last error: {str(last_exception)}"
        }