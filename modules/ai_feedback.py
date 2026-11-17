import json
import os
from typing import Dict, Any
import torch
from huggingface_hub import InferenceClient
from transformers import AutoModelForCausalLM, AutoTokenizer


class QwenVocalCoach:
    """
    Generates structured vocal coaching feedback and targeted exercises
    using Qwen 2.5 (via local Hugging Face Transformers or HF Inference API).
    """

    def __init__(self, model_id: str = "Qwen/Qwen2.5-3B-Instruct", use_api: bool = False):
        self.model_id = model_id
        self.use_api = use_api
        self.system_prompt = (
            "You are an encouraging, expert vocal coach. Analyze the provided JSON "
            "singing performance data (which includes Whisper lyric recognition, pitch metrics, "
            "rhythm accuracy, and vocal stability). Provide:\n"
            "1. **Performance Summary**: Clear, constructive feedback highlighting strengths and areas to improve.\n"
            "2. **Lyric & Diction Check**: Compare transcribed lyrics against target lyrics and note any unclear words.\n"
            "3. **Suggested Vocal Exercises**: Recommend 2-3 specific, step-by-step vocal exercises "
            "tailored directly to fix the singer's exact pitch, timing, or breath issues."
        )

        if self.use_api:
            token = os.getenv("HF_TOKEN")
            if not token:
                raise ValueError("Set the HF_TOKEN environment variable to use the Hugging Face Inference API.")
            self.client = InferenceClient(api_key=token)
        else:
            self.tokenizer = AutoTokenizer.from_pretrained(model_id)
            self.model = AutoModelForCausalLM.from_pretrained(
                model_id,
                dtype=torch.float16,
                device_map={"": "mps"}
            )

    def generate_feedback(self, performance_data: Dict[str, Any]) -> str:
        """
        Accepts combined analysis results (speech recognition + pitch/audio metrics)
        and returns readable coaching feedback and exercise recommendations.
        """
        user_prompt = (
            "Here are the structured analysis results from the singer's latest take:\n\n"
            f"```json\n{json.dumps(performance_data, indent=2)}\n```\n\n"
            "Generate the coaching feedback and exercise plan."
        )

        messages = [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": user_prompt},
        ]

        if self.use_api:
            response = self.client.chat.completions.create(
                model=self.model_id,
                messages=messages,
                max_tokens=700,
                temperature=0.6,
            )
            return response.choices[0].message.content

        text = self.tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        model_inputs = self.tokenizer([text], return_tensors="pt").to(self.model.device)

        with torch.no_grad():
            generated_ids = self.model.generate(
                **model_inputs,
                max_new_tokens=700,
                temperature=0.6,
                top_p=0.9,
            )

        generated_ids = [
            output_ids[len(input_ids):]
            for input_ids, output_ids in zip(model_inputs.input_ids, generated_ids)
        ]

        return self.tokenizer.batch_decode(generated_ids, skip_special_tokens=True)[0]


if __name__ == "__main__":
    sample_performance_results = {
        "song_metadata": {
            "title": "Fly Me to the Moon - Chorus",
            "key": "C Major",
            "tempo_bpm": 85,
        },
        "lyric_recognition": {
            "target_lyrics": "Fly me to the moon and let me play among the stars",
            "whisper_transcribed": "Fly me to the moon and let me pray among the stars",
            "confidence_score": 0.89,
        },
        "pitch_analysis": {
            "overall_accuracy_percent": 78.5,
            "average_deviation_cents": -18.4,
            "tendency": "Slightly flat on sustained high notes (E5 and F5)",
            "problem_words": ["moon (-28 cents)", "stars (-35 cents)"],
        },
        "rhythm_and_timing": {
            "on_beat_percent": 92.0,
            "tendency": "Slightly rushing into the phrase 'among the stars' by 120ms",
        },
        "vocal_tone_and_breath": {
            "breath_support_stability": "Moderate - noticeable airflow drop at the end of 4-bar phrases",
            "jaw_tension_detected": True,
        },
    }

    coach = QwenVocalCoach(model_id="Qwen/Qwen2.5-3B-Instruct", use_api=False)
    print(coach.generate_feedback(sample_performance_results))