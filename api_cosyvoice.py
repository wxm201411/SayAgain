import os
import sys
import argparse
import logging
logging.getLogger('matplotlib').setLevel(logging.WARNING)
from fastapi import FastAPI, UploadFile, Form, File
from fastapi.responses import StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
import numpy as np
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.append('{}'.format(ROOT_DIR))
sys.path.append('{}/third_party/Matcha-TTS'.format(ROOT_DIR))
from cosyvoice.cli.cosyvoice import CosyVoice, CosyVoice2
from cosyvoice.utils.file_utils import load_wav

app = FastAPI()
# set cross region allowance
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"])

def generate_data(model_output):
    for i in model_output:
        tts_audio = (i['tts_speech'].numpy() * (2 ** 15)).astype(np.int16).tobytes()
        yield tts_audio


@app.post("/add_zero_shot_spk")
async def add_zero_shot_spk(prompt_text: str = Form(), prompt_speech_16k: str = Form(), zero_shot_spk_id: str = Form()):
    # 从文件路径加载音频
    prompt_speech_data = load_wav(prompt_speech_16k, 16000)
    cosyvoice.add_zero_shot_spk(prompt_text, prompt_speech_data, zero_shot_spk_id)
    
    # 创建一个简单的生成器来返回成功响应
    def success_response():
        yield b'{"status": "success"}'
    
    return StreamingResponse(success_response(), media_type="application/json")


@app.post("/inference_zero_shot")
async def inference_zero_shot(tts_text: str = Form(), prompt_text: str = Form(), prompt_wav: UploadFile = File(), zero_shot_spk_id: str = Form()):
    prompt_speech_16k = load_wav(prompt_wav.file, 16000)
    model_output = cosyvoice.inference_zero_shot(tts_text, prompt_text, prompt_speech_16k, zero_shot_spk_id)
    return StreamingResponse(generate_data(model_output))

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port',
                        type=int,
                        default=50000)
    parser.add_argument('--model_dir',
                        type=str,
                        default='pretrained_models/CosyVoice2-0.5B',
                        help='local path or modelscope repo id')
    args = parser.parse_args()
    try:
        print("先尝试CosyVoice方法")
        cosyvoice = CosyVoice(args.model_dir)
    except Exception:
        print("这是CosyVoice2方法")
        try:
            cosyvoice = CosyVoice2(args.model_dir)
        except Exception:
            raise TypeError('no valid model_type!')
    uvicorn.run(app, host="0.0.0.0", port=args.port)