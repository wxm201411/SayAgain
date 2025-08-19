import os
import json

from core.audio import (
    extract_audio_from_video,
    extract_high_quality_speech_segment,
    separate_vocals_from_audio,
)
from core.subtitle import subtitle_transcribe, save_srt
from core.function import (
    remove_audio_and_subtitles_from_video,
    clear_cache,
    get_cache_dir,
    get_video_duration,
    merge_audio_and_subtitles_to_video,
    merge_audio_only_to_video,
)
from core.audio_merge import merge_audio_segments
from main_cosy_voice import process_cosy_voice

import logging

# 配置日志系统 - 屏蔽所有非错误信息
logging.basicConfig(level=logging.ERROR)

# 捕获所有warnings模块的警告
logging.captureWarnings(True)

# 获取所有已存在的日志记录器
existing_loggers = [logging.getLogger(name) for name in logging.root.manager.loggerDict]
# 设置所有日志记录器级别为ERROR
for logger in existing_loggers:
    logger.setLevel(logging.ERROR)

cache_dir = get_cache_dir()


def generate_subtitle_step(
    video_path, reference_audio=None, subtitle_model="paraformer"
):
    """
    第一步：生成字幕和参考音频对应的文本内容
    参数:
        video_path: 视频文件路径
        reference_audio: 参考音频文件路径（可选）
        subtitle_model: 字幕模型名称
    返回:
        tuple: (字幕文件路径, 参考音频对应的文本内容)
    """
    clear_cache()

    # print(
    #     f"生成字幕参数: video={video_path}, reference={reference_audio}, subtitle_model={subtitle_model}"
    # )

    # 提取视频中的音频文件（使用统一的音频参数）
    print("提取音频...")
    audio_path = extract_audio_from_video(video_path, sample_rate=16000, channels=1)

    # 分离人声，去除背景音乐（用于后续的音色克隆）
    print("正在分离人声，去除背景音...")
    vocals_path = separate_vocals_from_audio(
        audio_path, method="demucs"
    )  # 使用demucs方法

    print("字幕提取...")
    subtitle_transcribe(vocals_path, subtitle_model=subtitle_model)

    
    # 准备参考音频和对应的文本内容
    reference = reference_audio
    if not reference:
        print("没有上传参考音频，自动从视频中提取参考音频")
        reference = extract_high_quality_speech_segment(vocals_path)

    _, reference_subtitles = subtitle_transcribe(reference, prefix_output="reference_")

    # 把reference_subtitles合并成prompt_text
    prompt_text = ""
    for segment in reference_subtitles: 
        prompt_text += segment["text"] + " "

    prompt_text = prompt_text.strip()
    # print("reference_subtitles: ", reference_subtitles)
    print("prompt_text: ", prompt_text)
    
    # 保存prompt_text到缓存文件，供后续步骤使用
    prompt_text_file = os.path.join(cache_dir, "prompt_text.txt")
    with open(prompt_text_file, "w", encoding="utf-8") as f:
        f.write(prompt_text)
    
    return prompt_text


def generate_video_step(video_path, prompt_text, hard_subtitle="是"):
    """
    第二步：基于调整后的字幕生成最终视频
    参数:
        video_path: 视频文件路径
        prompt_text: 参考音频对应的文本内容
        hard_subtitle: 是否输出硬字幕
    返回:
        最终视频文件路径
    """
    # print(f"生成视频参数: video={video_path}, hard_subtitle={hard_subtitle}")

    # 获取原视频的后缀
    video_extension = os.path.splitext(video_path)[1]
    # print("video_extension: ", video_extension)

    # 检查必要的缓存文件是否存在
    audio_path = os.path.join(cache_dir, "audio.wav")
    reference_path = os.path.join(cache_dir, "reference.wav")
    srt_json_file = os.path.join(cache_dir, "subtitle.json")

    if not os.path.exists(audio_path):
        raise Exception("音频文件不存在，请先执行字幕生成步骤")
    if not os.path.exists(reference_path):
        raise Exception("参考音频文件不存在，请先执行字幕生成步骤")
    if not os.path.exists(srt_json_file):
        raise Exception("字幕文件不存在，请先执行字幕生成步骤")

    print("调用CosyVoice2服务合成音频...")

    output = os.path.join(cache_dir, "output.wav")

    # 获取视频总时长
    total_time = get_video_duration(video_path)
    print("视频总时长: ", total_time)
    now_path = os.getcwd()

    # 直接调用CosyVoice处理函数
    success = process_cosy_voice(
        srt_file=srt_json_file,
        project_path=now_path,
        reference_audio_file=reference_path,
        prompt_text=prompt_text,
    )

    subtitle_merged_path = os.path.join(cache_dir, "subtitle_merged.json")
    if success and os.path.exists(subtitle_merged_path):
        print("调用CosyVoice2服务合成音频完成")
    else:
        raise Exception("调用CosyVoice2服务合成音频失败")

    # 合并音频
    merge_audio_segments(total_time)

    print("删除原视频的字幕和音频...")
    video_without_audio, subtitle_info = remove_audio_and_subtitles_from_video(
        video_path, video_extension
    )
    print(f"已删除音频和字幕，生成文件: {video_without_audio}")
    if video_without_audio == "":
        raise Exception("清除原视频失败")

    # 根据字幕类型信息决定是否添加字幕
    should_add_subtitle = subtitle_info["should_add_subtitle"]

    # 去掉字幕中最后的标点符号并保存最终的字幕文件
    output_subtitle = os.path.join(cache_dir, "subtitle.srt")
    with open(os.path.join(cache_dir, "subtitle.json"), "r", encoding="utf-8") as f:
        original_srts = json.load(f)
    save_srt(output_subtitle, original_srts)

    print(
        f"字幕类型检测: 硬字幕={subtitle_info['has_hard_subtitle']}, 软字幕={subtitle_info['has_soft_subtitle']}"
    )
    print(f"是否添加新字幕: {'是' if should_add_subtitle else '否'}")

    # 合并音频和字幕到视频
    try:

        if hard_subtitle == "是":
            print(
                f"使用ffmpeg把音频 output.wav 和 字幕 output_subtitle.srt 合并到视频 {video_without_audio} 中..."
            )
            final_video = merge_audio_and_subtitles_to_video(
                video_path=video_without_audio,
                audio_path=output,
                subtitle_path=output_subtitle,
            )
        else:
            print(
                f"使用ffmpeg把音频 output.wav 合并到视频 {video_without_audio} 中..."
            )
            final_video = merge_audio_only_to_video(
                video_path=video_without_audio,
                audio_path=output,
            )
        print(f"最终视频生成完成: {final_video}")
        print("音频处理完成。")

    except RuntimeError as e:
        print(f"合并失败: {e}")
        raise

    print("原视频总时长: ", total_time)
    print("清除音频后的视频总时长: ", get_video_duration(video_without_audio))
    print("合并后的视频总时长: ", get_video_duration(final_video))

    return final_video