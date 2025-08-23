import os
import json
import time
import logging
import requests
import numpy as np
import torchaudio
import subprocess
import sys
from typing import List, Dict, Any

api_url = "http://localhost:50000"


# 配置日志系统 - 屏蔽所有非错误信息
logging.basicConfig(level=logging.ERROR)

# 捕获所有warnings模块的警告
logging.captureWarnings(True)

# 获取所有已存在的日志记录器
existing_loggers = [logging.getLogger(name) for name in logging.root.manager.loggerDict]
# 设置所有日志记录器级别为ERROR
for logger in existing_loggers:
    logger.setLevel(logging.ERROR)

def print_progress(message):
    """打印带时间戳的进度信息"""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}", flush=True)


def clear_gpu_memory():
    """清理GPU内存"""
    import gc
    gc.collect()


def merge_subtitles(subtitles, max_gap=10):
    """
    合并字幕，将 end 与下一段 start 相同（或相差不超过 max_gap 毫秒）的合并成一段
    :param subtitles: 字幕列表
    :param max_gap: 最大允许间隔（毫秒）
    :return: 合并后的字幕列表
    """
    if not subtitles:
        return []

    merged = []
    i = 0

    while i < len(subtitles):
        current = subtitles[i].copy()  # 复制当前字幕
        current["index"] = [i]  # 初始化当前字幕的索引列表

        # 检查是否需要与后续字幕合并
        while i + 1 < len(subtitles):
            next_subtitle = subtitles[i + 1]

            # 计算间隔（毫秒）
            gap = next_subtitle["start"] - current["end"]

            if gap <= max_gap:
                # 尝试合并字幕
                merged_text = current["text"] + " " + next_subtitle["text"]

                # print(f"合并第 {i+1} 段和第 {i+2} 段字幕，间隔 {gap}ms")
                current["text"] = merged_text
                current["end"] = next_subtitle["end"]  # 更新结束时间
                current["index"].append(i + 1)  # 添加被合并字幕的索引
                i += 1  # 移动到下一个字幕

            else:
                # print(f"第 {i+1} 段和第 {i+2} 段字幕间隔 {gap}ms 超过 {max_gap}ms，不合并")
                break  # 间隔太大，不再合并

        merged.append(current)
        i += 1

    print(f"合并前字幕数量: {len(subtitles)}, 合并后字幕数量: {len(merged)}")
    return merged


def call_cosyvoice_api(text: str, prompt_text: str, prompt_wav_path: str, zero_shot_spk_id: str) -> Dict[str, Any]:
    """
    调用CosyVoice API进行zero-shot语音合成
    :param text: 要合成的文本
    :param prompt_text: 提示文本（参考音频对应的文本内容）
    :param prompt_wav_path: 参考音频文件路径
    :param zero_shot_spk_id: zero-shot说话人ID
    :param api_url: API服务器地址
    :return: 包含音频数据的字典
    """
    try:
        # 准备请求数据
        data = {
            "tts_text": text,
            "prompt_text": "",
            "instruct_text":"",
            "zero_shot_spk_id": zero_shot_spk_id
        }
        
        # 准备文件上传
        with open(prompt_wav_path, "rb") as f:
            files = {"prompt_wav": ("prompt.wav", f, "audio/wav")}
            
            # 发送POST请求到inference_zero_shot端点
            response = requests.post(f"{api_url}/inference_zero_shot", data=data, files=files)
            
        if response.status_code != 200:
            print(f"API调用失败，状态码: {response.status_code}, 响应: {response.text}")
            return None
            
        # 读取音频数据流
        audio_data = b''
        for chunk in response.iter_content(chunk_size=8192):
            if chunk:
                audio_data += chunk
                
        # 将字节数据转换为numpy数组
        audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / (2 ** 15)
        
        # 转换为torch张量
        import torch
        audio_tensor = torch.from_numpy(audio_array).unsqueeze(0)  # 添加通道维度
        
        return {"tts_speech": audio_tensor}
        
    except Exception as e:
        print(f"API调用异常: {e}")
        return None

def register_zero_shot_spk(prompt_wav_path: str, prompt_text: str):
    """
    注册zero-shot说话人
    :param prompt_wav_path: 参考音频文件路径
    :param prompt_text: 提示文本（参考音频对应的文本内容）
    :param api_url: API服务器地址
    :return: 注册结果
    """
    # 生成唯一的zero_shot_spk_id
    zero_shot_spk_id = "zero_shot_spk_" + str(int(time.time() * 1000000))
    
    # 调用add_zero_shot_spk方法注册说话人
    try:
        data = {
            "prompt_speech_16k": prompt_wav_path,
            "prompt_text": prompt_text, 
            "zero_shot_spk_id": zero_shot_spk_id
        }
        # print("data: ", data)

        response = requests.post(f"{api_url}/add_zero_shot_spk", data=data)
            
        if response.status_code != 200:
            print(f"注册zero-shot说话人失败，状态码: {response.status_code}, 响应: {response.text}")
            print("由于注册失败，程序将退出")
            return None
    except Exception as e:
        print(f"注册zero-shot说话人异常: {e}")
        print("由于注册异常，程序将退出")
        return None


    return zero_shot_spk_id


def batch_inference_api(texts: List[str], prompt_text: str, prompt_wav_path: str, zero_shot_spk_id: str = None) -> List[str]:
    """
    逐个处理文本推理函数 - 使用zero-shot API调用并直接保存音频
    :param texts: 文本列表
    :param prompt_text: 提示文本（参考音频对应的文本内容）
    :param prompt_wav_path: 参考音频文件路径
    :param zero_shot_spk_id: zero-shot说话人ID
    :return: 保存的音频文件路径列表
    注意：如果注册zero-shot说话人失败或出现异常，程序将直接退出
    """
    saved_files = []
    sample_rate = 16000  # CosyVoice默认采样率
    
    print_progress("使用文本转语音模型进行逐个文本处理")
    save_dir = "cache"
    
    # 确保保存目录存在
    if save_dir and not os.path.exists(save_dir):
        os.makedirs(save_dir, exist_ok=True)
    
    # 逐个处理文本
    for i, text in enumerate(texts):
        try:
            # 清理内存
            if i % 2 == 0:
                clear_gpu_memory()
            
            print_progress(f"正在处理文本 {i+1}/{len(texts)}")
            
            # 调用zero-shot API
            result = call_cosyvoice_api(text, prompt_text, prompt_wav_path, zero_shot_spk_id)
            
            if result is not None:
                # 直接保存音频文件
                if save_dir:
                    output_path = os.path.join(save_dir, f"audio_{i}.wav")
                else:
                    output_path = f"audio_{i}.wav"
                    
                try:
                    torchaudio.save(output_path, result["tts_speech"], sample_rate)
                    saved_files.append(output_path)
                    print_progress(f"音频 {i+1}/{len(texts)} 已保存至: {output_path}")
                except Exception as e:
                    print(f"音频 {i+1} 保存失败: {e}")
                    # 添加空路径占位
                    saved_files.append("")
            else:
                # 添加空路径占位
                saved_files.append("")
                print(f"音频 {i+1} 生成失败")
                
        except Exception as e:
            print(f"zero-shot API推理错误: {e}")
            # 添加空路径占位
            saved_files.append("")
    
    return saved_files


def process_cosy_voice_cmd(project_path):
    """
    CosyVoice 语音合成处理函数 - 使用命令行方式直接调用模型（适配手工调整的cmd_cosyvoice.py）

    参数:
        project_path: 项目路径

    返回:
        bool: 处理是否成功
    """
    print_progress("正在使用命令行方式调用CosyVoice...")
    
    # 构建命令 - 直接在cmd中切换目录
    # 相当于: cd /d "CosyVoiceModel路径" && python_venv\python.exe cmd_cosyvoice.py --cache_dir "cache路径"
    
    python_exe = os.path.join("python_venv", "python.exe")
    cache_dir = os.path.join(project_path, "cache")
    
    # 使用Windows的cmd命令来切换目录并执行
    cmd_command = f'cd CosyVoiceModel && "{python_exe}" cmd_cosyvoice.py --cache_dir "{cache_dir}"'
    
    print_progress("开始执行命令行合成...")
    try:
        # print_progress(f"执行命令: {cmd_command}")

        # 使用Popen实现实时日志输出
        process = subprocess.Popen(
            cmd_command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=True,
            bufsize=1,
            universal_newlines=True
        )
        
        # 实时读取标准输出
        if process.stdout:
            for line in iter(process.stdout.readline, ''):
                if line:
                    print_progress(line.strip())
        
        # 实时读取标准错误
        if process.stderr:
            for line in iter(process.stderr.readline, ''):
                if line:
                    print_progress(f"[ERROR] {line.strip()}")
        
        # 等待进程完成
        process.wait()
        
        if process.returncode == 0:
            print_progress("命令行合成执行成功")
            return True
        else:
            print_progress(f"命令行合成执行失败，返回码: {process.returncode}")
            return False
            
    except Exception as e:
        print_progress(f"执行命令行合成时出错: {e}")
        return False


def process_cosy_voice(
    srt_file, project_path, reference_audio_file, prompt_text, use_cmd=True):
    """
    CosyVoice 语音合成处理函数 - 支持API和命令行两种方式

    参数:
        srt_file: 字幕文件路径
        project_path: 项目路径
        reference_audio_file: 参考音频文件路径
        prompt_text: 提示文本（参考音频对应的文本内容）
        use_cmd: 是否使用命令行方式，默认为False使用API方式
        api_url: API服务器地址（仅在use_cmd=False时需要）

    返回:
        bool: 处理是否成功
    """
    # 加载字幕文件
    try:
        with open(srt_file, "r", encoding="utf-8") as f:
            subtitles = json.load(f)
        print_progress("字幕文件加载成功")
    except Exception as e:
        print(f"字幕文件加载错误: {e}")
        return False

    # 合并字幕，增加文本长度限制
    print_progress("正在合并字幕文本...")
    merged_subtitles = merge_subtitles(subtitles)

    # 保存JSON文件
    merged_subtitle_path = os.path.join(project_path, "cache", "subtitle_merged.json")
    try:
        with open(merged_subtitle_path, "w", encoding="utf-8") as f:
            json.dump(merged_subtitles, f, ensure_ascii=False, indent=4)
        print_progress("合并字幕保存成功")
    except Exception as e:
        print(f"合并字幕保存失败: {e}")
        return False

    if use_cmd:
        return process_cosy_voice_cmd(project_path)
    else:
        return process_cosy_voice_api(merged_subtitles, project_path, reference_audio_file, prompt_text)


def process_cosy_voice_api(merged_subtitles, project_path, reference_audio_file, prompt_text):
    """
    CosyVoice 语音合成处理函数 - 使用zero-shot API调用（原API方式）

    参数:
        srt_file: 字幕文件路径
        project_path: 项目路径
        reference_audio_file: 参考音频文件路径
        prompt_text: 提示文本（参考音频对应的文本内容）
        api_url: API服务器地址

    返回:
        bool: 处理是否成功
    """
    print_progress("正在初始化CosyVoice API客户端...")
    print_progress(f"API服务器地址: {api_url}")

    print_progress(f"正在加载参考音频: {reference_audio_file}")
    try:
        # 验证参考音频文件是否存在
        if not os.path.exists(reference_audio_file):
            print(f"参考音频文件不存在: {reference_audio_file}")
            return False
        print_progress("参考音频文件验证成功")
    except Exception as e:
        print(f"参考音频文件验证错误: {e}")
        return False

    # 注册zero-shot说话人
    try:
        zero_shot_spk_id = register_zero_shot_spk(reference_audio_file, prompt_text)
        if zero_shot_spk_id is None:
            return False
    except Exception as e:
        print(f"注册zero-shot说话人失败: {e}")
        return False

    # 预处理所有文本
    texts = [subtitle["text"] for subtitle in merged_subtitles]
    print_progress(f"开始批处理推理，共 {len(texts)} 段文本")

    try:
        # 使用zero-shot API批处理推理
        all_results = batch_inference_api(texts, prompt_text, reference_audio_file, zero_shot_spk_id)

        if len(all_results) != len(texts):
            print(
                f"警告: 推理结果数量 {len(all_results)} 与文本数量 {len(texts)} 不匹配"
            )

        # 保存音频文件
        sample_rate = 16000  # CosyVoice默认采样率
        for j, result in enumerate(all_results):
            if j < len(texts) and result is not None:
                output_path = os.path.join(project_path, "cache", f"audio_{j}.wav")
                try:
                    torchaudio.save(
                        output_path, result["tts_speech"], sample_rate
                    )
                    print_progress(f"音频 {j+1}/{len(all_results)} 已保存至: {output_path}")
                except Exception as e:
                    print(f"音频 {j+1} 保存失败: {e}")
                    continue

        print_progress("所有音频生成完成")

    except Exception as e:
        print(f"zero-shot API批处理推理过程中发生错误: {e}")
        # 不再回退到逐个处理模式
        print_progress("批处理失败")

    # 最终清理
    clear_gpu_memory()
    return True

