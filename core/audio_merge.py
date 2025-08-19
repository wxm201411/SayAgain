import json
import os

from .function import get_cache_dir, get_configured_audiosegment

# 获取已配置的 AudioSegment
AudioSegment = get_configured_audiosegment()


def merge_audio_segments(total_time=0.0):
    """
    根据subtitle_texts中的start和end时间合并音频文件

    参数:
    subtitle_texts: 包含start, end和audio字段的字典列表
    output_file: 输出文件路径
    """
    cache_dir = get_cache_dir()
    with open(
        os.path.join(cache_dir, "subtitle_merged.json"), "r", encoding="utf-8"
    ) as f:
        output_srts = json.load(f)

    # print(f"[DEBUG] 开始音频合并 - 目标总时长: {total_time}s")
    # print(f"[DEBUG] 字幕段数: {len(output_srts)}")

    # 创建一个空的音频段用于存放最终结果
    merged_audio = AudioSegment.silent(duration=0)
    last_end_time = 0.0

    for i, subtitle in enumerate(output_srts):
        start_time = subtitle["start"]
        end_time = subtitle["end"]
        target_duration_ms = int(end_time - start_time)

        # print(
        #     f"[DEBUG] 处理字幕段 {i}: start={start_time}ms, end={end_time}ms, duration={target_duration_ms}ms"
        # )

        # 将开始时间前的空白部分添加到merged_audio中
        if start_time > last_end_time:
            silence_duration = int(start_time - last_end_time)
            # print(f"[DEBUG] 添加前置空白: {silence_duration}ms")
            merged_audio += AudioSegment.silent(duration=silence_duration)

        # 加载音频文件
        audio_file = os.path.join(cache_dir, f"audio_{i}.wav")
        # print("audio_file: ", audio_file)

        combined_audio = AudioSegment.from_wav(audio_file)

        actual_duration_ms = len(combined_audio)
        # print(f"[DEBUG] 原始音频时长: {actual_duration_ms}ms")

        # 检查音频时长并调整
        if actual_duration_ms > target_duration_ms:
            # 如果音频太长，适当加速以匹配目标时长
            speed_ratio = actual_duration_ms / target_duration_ms
            combined_audio = combined_audio.speedup(playback_speed=speed_ratio)
            # print(f"[DEBUG] 音频加速: ratio={speed_ratio:.2f}")

        # 重新检查音频时长并调整
        actual_duration_ms = len(combined_audio)

        if actual_duration_ms < target_duration_ms:
            # 如果音频太短，用空白音频填充
            silence_duration = target_duration_ms - actual_duration_ms
            adjusted_audio = combined_audio + AudioSegment.silent(
                duration=silence_duration
            )
            # print(f"[DEBUG] 音频填充: {silence_duration}ms")
        else:
            # 时长正好匹配
            adjusted_audio = combined_audio
            # print(f"[DEBUG] 音频时长匹配")

        # 将调整后的音频添加到合并的音频中
        merged_audio += adjusted_audio

        last_end_time = end_time
        # print(f"[DEBUG] 当前总时长: {len(merged_audio)}ms")

    print(
        f"[DEBUG] 音频合并完成 - last_end_time: {last_end_time}ms, total_time: {total_time*1000}ms"
    )
    # print(f"[DEBUG] 需要填充时长: {(total_time*1000 - last_end_time)}ms")

    if last_end_time < total_time * 1000:  # 修正单位比较
        # 如果音频长度不足，用空白音频填充
        silence_duration = int((total_time * 1000 - last_end_time))
        # print(f"[DEBUG] 正在填充空白音频: {silence_duration}ms")
        merged_audio += AudioSegment.silent(duration=silence_duration)
    # else:
        # print(f"[DEBUG] 无需填充，音频长度已足够")

    # 导出最终合并的音频文件
    output_file = os.path.join(cache_dir, "output.wav")
    final_duration_ms = len(merged_audio)
    final_duration_sec = final_duration_ms / 1000.0

    merged_audio.export(output_file, format="wav")
    print(f"合并音频已保存至: {output_file}")
    # print(f"[DEBUG] 最终音频时长: {final_duration_ms}ms ({final_duration_sec}s)")
    # print(f"[DEBUG] 目标时长: {total_time}s")
    # print(f"[DEBUG] 时长差异: {total_time - final_duration_sec}s")
