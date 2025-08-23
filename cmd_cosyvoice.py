import os
import sys
import argparse
import time
import torchaudio
import torch
import json

import logging
logging.getLogger('matplotlib').setLevel(logging.WARNING)

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.append('{}'.format(ROOT_DIR))
sys.path.append('{}/third_party/Matcha-TTS'.format(ROOT_DIR))
from cosyvoice.cli.cosyvoice import CosyVoice, CosyVoice2
from cosyvoice.utils.file_utils import load_wav




def main():
    """命令行主函数 - 极简版本，只需要cache目录"""
    parser = argparse.ArgumentParser(description='CosyVoice命令行语音合成工具 - 极简版')
    parser.add_argument('--cache_dir', type=str, required=True,
                        help='cache绝对目录路径')
    
    args = parser.parse_args()
    cache_dir = args.cache_dir
    # 检查cache目录是否存在
    if not os.path.exists(cache_dir):
        raise FileNotFoundError(f"错误: cache目录不存在: {cache_dir}")
    else:
        print(f"cache目录存在: {cache_dir}")

    # 默认模型路径
    model_dir = "pretrained_models/CosyVoice2-0.5B"

    try:
        print("先尝试CosyVoice方法")
        cosyvoice = CosyVoice(model_dir)
    except Exception:
        print("这是CosyVoice2方法")
        try:
            cosyvoice = CosyVoice2(model_dir)
        except Exception as e:
            raise RuntimeError(f"初始化CosyVoice2失败: {e}")

    # zero_shot usage
    prompt_speech_16k = load_wav(f'{cache_dir}/reference.wav', 16000)

    # 加载参考音频提示词：
    prompt_text = ""
    try:
        with open(f'{cache_dir}/reference.txt', 'r', encoding='utf-8') as f:
            prompt_text = f.read().strip()
    except Exception as e:
        raise FileNotFoundError(f"读取参考文本文件失败: {e}")

    # 生成说话人ID
    zero_shot_spk_id = "sayagain" + str(int(time.time() * 1000000))
    assert cosyvoice.add_zero_shot_spk(prompt_text, prompt_speech_16k, zero_shot_spk_id) is True

    # 加载字幕
    subtitle_json = []
    try:
        with open(f'{cache_dir}/subtitle_merged.json', 'r', encoding='utf-8') as f:
            subtitle_json = json.load(f)
    except Exception as e:
        raise FileNotFoundError(f"读取字幕文件失败: {e}")       


    
    # 为每个字幕项生成音频片段
    for idx, item in enumerate(subtitle_json):
        text = item['text']
        print(f"正在处理第 {idx+1}/{len(subtitle_json)} 段: {text[:50]}...")
        
        # 用于存储所有音频片段
        audio_segments = []

        # 生成音频
        for j in cosyvoice.inference_zero_shot(text, '', '', zero_shot_spk_id=zero_shot_spk_id, stream=False):
            # 保存音频片段到列表中，而不是直接保存到文件
            audio_segments.append(j['tts_speech'])
    
        # 如果有生成的音频片段，则合并并保存
        if audio_segments:
            # 合并所有音频片段
            combined_audio = torch.cat(audio_segments, dim=1)
            # 保存合并后的音频
            torchaudio.save(f'{cache_dir}/audio_{idx}.wav', combined_audio, cosyvoice.sample_rate)
            print(f"所有音频片段已合并并保存为 {cache_dir}/audio_{idx}.wav")
        else:
            print("没有生成任何音频片段")
        
        cosyvoice.save_spkinfo()


if __name__ == '__main__':
    main()