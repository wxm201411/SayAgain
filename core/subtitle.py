import torch
import whisperx
import gc
from .function import get_cache_dir
import os
import re
from funasr import AutoModel

punct_pattern = re.compile(r"[\W_]", re.UNICODE)  # 匹配非单词字符和下划线
model_path = (
    os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "iic"
    )
    + os.path.sep
)


def _subtitle_transcribe_with_whisperx(audio_path, device):
    """
    使用WhisperX转录
    """
    whisper_name = "small"
    compute_type = "float32"

    # 4. 加载音频
    print("正在加载音频...")
    audio = whisperx.load_audio(audio_path)

    # 5. Whisper转录阶段
    words_arr = []
    # 加载WhisperX模型
    print("正在加载Whisper模型...")
    model = whisperx.load_model(
        whisper_name,
        device,
        compute_type=compute_type
    )

    print("正在转录音频...")

    # WhisperX转录，使用默认的VAD设置
    result = model.transcribe(
        audio, batch_size=1, language="zh", task="transcribe"  # 明确指定中文
    )

    print(f"检测到语言: {result.get('language', 'unknown')}")
    print(f"原始转录段数: {len(result['segments'])}")

    # 繁简转换（在对齐之前进行）
    from opencc import OpenCC

    cc = OpenCC("t2s")  # 繁体转简体
    print("已加载OpenCC繁简转换")

    # 对转录结果进行繁简转换
    for segment in result["segments"]:
        if segment.get("text"):
            segment["text"] = cc.convert(segment["text"])
    print("已完成转录结果的繁简转换")

    # 词级对齐
    if result.get("language") and result["segments"]:
        print("正在进行词级对齐...")
        print(result["segments"])
        model_a, metadata = whisperx.load_align_model(
            language_code=result["language"], device=device
        )
        aligned_result = whisperx.align(
            result["segments"],
            model_a,
            metadata,
            audio,
            device,
            return_char_alignments=False,
        )
        # print(aligned_result["segments"])

        for item_block in aligned_result["segments"]:
            for item in item_block["words"]:
                words_arr.append(
                    [item["word"], int(item["start"] * 1000), int(item["end"] * 1000)]
                )

        # 释放对齐模型
        del model_a, metadata

    # 释放Whisper模型和音频数据
    del model, audio, result

    return words_arr


def _is_punctuation(char):
    """判断字符是否为标点(支持中英文)"""
    # 兼容Python re模块的标点匹配模式
    _is_punctuation = punct_pattern.match(char) and not char.isspace()
    return _is_punctuation


def _char_with_timestamp(text, timestamps):
    """
    把文本与时间戳对应起来
    """
    result = []
    ts_index = 0

    for char in text:
        is_pun = _is_punctuation(char)
        if is_pun and ts_index > 0:
            _, prev_end = timestamps[ts_index - 1]
            result.append([char, prev_end, prev_end])
        else:
            # 添加数组越界保护
            if ts_index >= len(timestamps):
                ts_index = len(timestamps) - 1
            start_ms, end_ms = timestamps[ts_index]
            result.append([char, start_ms, end_ms])
            ts_index += 1

    return result


def _add_punctuation_by_timestamp(text_whth_imestamp, threshold=1000):
    """根据时间戳间隔大于阈值给文本添加标点符号，从而增强字幕的正确性"""
    result = []

    for i in range(len(text_whth_imestamp) - 1):
        current_item = text_whth_imestamp[i]
        result.append(current_item)

        # 仅处理非标点字符
        if not _is_punctuation(current_item[0]):
            next_item = text_whth_imestamp[i + 1]

            # 时间差检测与标点检查双重验证
            time_diff = next_item[1] - current_item[2]
            if time_diff > threshold * 2:
                # 超过两倍阈值使用句号
                punctuation = ("。", current_item[2], current_item[2] + 1)
                result.append(punctuation)
            elif time_diff > threshold:
                # 普通超阈值使用逗号
                punctuation = ("，", current_item[2], current_item[2] + 1)
                result.append(punctuation)

    # 安全处理最后字符
    if text_whth_imestamp:
        result.append(text_whth_imestamp[-1])

    return result


def _mark_srt(text_whth_imestamp):
    """
    根据手机竖屏视频字幕规范生成SRT格式字幕

    规范要求：
    - 单行字数：≤15个汉字（推荐10-15字）
    - 显示时长：1.5-7秒（理想3-5秒）
    - 语义完整：避免拆分完整词语

    参数:
        text_whth_imestamp: 包含字符、开始时间、结束时间的列表
    """
    if not text_whth_imestamp:
        return []

    # 合并连续字符形成有意义的字幕片段
    segments = []
    current_segment = []
    current_text = ""
    segment_start = None
    segment_end = None

    for char, start, end in text_whth_imestamp:
        if char.isspace() and not current_text.strip():
            continue

        if segment_start is None:
            segment_start = start

        current_segment.append([char, start, end])
        current_text += char
        segment_end = end

        # 检查是否达到字数限制或遇到标点符号
        char_count = len(current_text.strip())

        # 遇到逗号、句号或字数达到15字时分割
        letter = ["，", "。", "！", "？", "；", "："]
        if char in letter or (char_count >= 15 and _is_punctuation(char)):
            if current_text.strip():
                segments.append(
                    {
                        "text": current_text.strip(),
                        "start": segment_start,
                        "end": segment_end,
                        "chars": current_segment,
                    }
                )
                current_segment = []
                current_text = ""
                segment_start = None
                segment_end = None

    # 处理剩余文本
    if current_text.strip():
        segments.append(
            {
                "text": current_text.strip(),
                "start": segment_start,
                "end": segment_end,
                "chars": current_segment,
            }
        )

    # 调整字幕时长，确保在规范范围内
    adjusted_segments = []
    for segment in segments:
        text = segment["text"]
        start = segment["start"]
        end = segment["end"]
        chars = segment["chars"]
        duration = end - start

        # 调整时长
        if duration < 1500:  # 小于1.5秒
            end = start + 1500
        elif duration > 7000:  # 大于7秒
            # 长文本可能需要拆分
            if len(text) > 15:
                # 按语义拆分长文本
                words = list(text)
                mid_point = len(words) // 2

                # 寻找合适的拆分点
                split_pos = mid_point
                for i in range(mid_point - 2, mid_point + 3):
                    if i < len(words) and words[i] in [
                        "，",
                        "。",
                        "！",
                        "？",
                        "；",
                        "：",
                    ]:
                        split_pos = i + 1
                        break

                if split_pos > 0 and split_pos < len(words):
                    # 拆分为两个字幕
                    first_part = "".join(words[:split_pos])
                    second_part = "".join(words[split_pos:])

                    mid_time = start + (end - start) * split_pos // len(words)

                    # 计算拆分后的chars
                    first_chars = chars[:split_pos]
                    second_chars = chars[split_pos:]

                    adjusted_segments.append(
                        {
                            "text": first_part,
                            "start": start,
                            "end": min(mid_time, start + 5000),
                            "word": first_chars,
                        }
                    )

                    adjusted_segments.append(
                        {
                            "text": second_part,
                            "start": min(mid_time, start + 5000),
                            "end": end,
                            "word": second_chars,
                        }
                    )
                    continue
            else:
                # 短文本但时长过长，缩短时长
                end = start + min(duration, 5000)

        adjusted_segments.append(
            {"text": text, "start": start, "end": end, "word": chars}
        )

    return adjusted_segments


def _subtitle_transcribe_with_paraformer(audio_path, hotword=""):
    vad_model = model_path + "speech_fsmn_vad_zh-cn-16k-common-pytorch"
    punc_model = model_path + "punc_ct-transformer_zh-cn-common-vocab272727-pytorch"
    model_dir = (
        model_path
        + "speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch"
    )
    model = AutoModel(
        model=model_dir, vad_model=vad_model, punc_model=punc_model, disable_update=True
    )
    res = model.generate(input=audio_path, batch_size_s=300, hotword=hotword)
    # print(res)

    text_arr = []
    for item in res:
        print("原始文本:")
        print(item["text"])

        # 实现每个字旁边都带时间戳的功能
        segments = _char_with_timestamp(item["text"], item["timestamp"])
        text_arr.extend(segments)

    return text_arr


def save_srt(cache_filepath, segments):
    """
    将字幕段保存为SRT格式文件到cache目录
    """
    with open(cache_filepath, "w", encoding="utf-8") as f:
        for i, segment in enumerate(segments, 1):
            start_time = segment["start"]
            end_time = segment["end"]
            text = segment.get("text", "").strip()

            # 转换时间格式为SRT格式 (HH:MM:SS,mmm)
            start_srt = _format_time_for_srt(start_time)
            end_srt = _format_time_for_srt(end_time)

            # 写入SRT格式
            f.write(f"{i}\n")
            f.write(f"{start_srt} --> {end_srt}\n")
            f.write(f"{text}\n\n")

    print(f"字幕文件已保存到: {cache_filepath}")


def _save_json(cache_filepath, segments):
    """
    将字幕段保存为JSON格式文件到cache目录
    """
    import json

    # 保存为JSON格式
    with open(cache_filepath, "w", encoding="utf-8") as f:
        json.dump(segments, f, ensure_ascii=False, indent=2)

    print(f"JSON字幕文件已保存到: {cache_filepath}")


def _format_time_for_srt(seconds):
    """
    将秒数转换为SRT时间格式 (HH:MM:SS,mmm)
    """
    seconds = float(seconds / 1000)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    milliseconds = int((seconds % 1) * 1000)

    return f"{hours:02d}:{minutes:02d}:{secs:02d},{milliseconds:03d}"


def add_smart_punctuation(text):
    """
    智能添加标点符号
    基于语音识别文本的特点，在合适的位置添加标点符号
    针对中文语音转录进行优化
    """
    if not text or not text.strip():
        return text

    text = text.strip()

    # 如果已经有标点符号，直接返回
    if any(punct in text for punct in "。！？；：，、"):
        return text

    import re

    # 1. 处理疑问句
    question_patterns = [
        # 疑问词
        r"(什么|哪里|哪个|怎么|为什么|多少|几个|谁|何时|如何|哪儿|咋样|咋办)",
        # 疑问语气词
        r"(是吗|对吗|好吗|行吗|可以吗|能吗|会吗|对不对|是不是)",
        # 语气助词
        r"(吗|呢|啊|吧)$",
    ]

    for pattern in question_patterns:
        if re.search(pattern, text):
            # 如果文本以疑问词结尾，添加问号
            if re.search(pattern, text):
                text = re.sub(
                    r"(" + pattern.strip("()") + r")(?![。！？])", r"\1？", text
                )
                break

    # 2. 处理感叹句
    exclamation_patterns = [
        r"(哇|啊|呀|哎呀|天哪|太好了|真的|不错|厉害|棒|赞|好棒|太棒了|amazing|wow)",
        r"(完了|糟了|坏了|不好|麻烦了)",
    ]

    for pattern in exclamation_patterns:
        if re.search(pattern, text):
            text = re.sub(r"(" + pattern.strip("()") + r")(?![。！？])", r"\1！", text)
            break

    # 3. 在连接词和转折词前添加逗号
    conjunction_patterns = [
        # 转折连词
        r"(?<![，。！？；：])(但是|然后|接着|然而|不过|而且|另外|此外|还有)",
        # 因果连词
        r"(?<![，。！？；：])(因为|所以|因此|由于|既然|如果|虽然|尽管|即使)",
        # 顺序连词
        r"(?<![，。！？；：])(首先|其次|最后|总之|总的来说|换句话说|也就是说)",
        # 时间连词
        r"(?<![，。！？；：])(之前|之后|以前|以后|当时|现在|后来|接下来)",
    ]

    for pattern in conjunction_patterns:
        text = re.sub(pattern, r"，\1", text)

    # 4. 在常见的停顿词后添加逗号
    pause_after_patterns = [
        r"(的话|时候|情况下|方面|角度|来说|看来|说来)(?![，。！？；：])",
        r"(这样|那样|这种|那种|这个|那个|这里|那里|这边|那边)(?![，。！？；：])",
        r"(比如|例如|就是|也就是|换句话说)(?![，。！？；：])",
    ]

    for pattern in pause_after_patterns:
        text = re.sub(pattern, r"\1，", text)

    # 5. 处理数字和量词后的停顿
    number_patterns = [
        r"([一二三四五六七八九十百千万亿\d]+)(个|只|条|本|张|件|次|遍|年|月|日|天|小时|分钟|秒)(?![，。！？；：])",
        r"(第[一二三四五六七八九十\d]+)(个|次|遍|段|部分|章|节)(?![，。！？；：])",
    ]

    for pattern in number_patterns:
        text = re.sub(pattern, r"\1\2，", text)

    # 6. 如果文本较长且没有任何标点，智能分割
    if len(text) > 20 and not re.search(r"[，。！？；：]", text):
        # 寻找自然的分割点
        split_points = []

        # 寻找连词位置
        for match in re.finditer(
            r"(但是|然后|接着|而且|另外|因为|所以|如果|虽然)", text
        ):
            split_points.append(match.start())

        # 寻找"的"字结构
        for match in re.finditer(r"的(?![，。！？；：])", text):
            if match.end() < len(text) - 5:  # 确保后面还有足够的内容
                split_points.append(match.end())

        # 选择最接近中点的分割点
        if split_points:
            mid_point = len(text) // 2
            best_split = min(split_points, key=lambda x: abs(x - mid_point))
            if 5 < best_split < len(text) - 5:  # 确保分割点不在开头或结尾
                text = text[:best_split] + "，" + text[best_split:]

    # 7. 如果文本结尾没有标点符号，添加合适的标点
    if not re.search(r"[。！？；：]$", text):
        # 根据文本内容和语气判断标点
        if re.search(r"[什么哪里哪个怎么为什么多少几个谁何时如何吗呢啊吧]$", text):
            text += "？"
        elif re.search(
            r"[哇啊呀哎呀天哪太好了真的不错厉害棒赞好棒太棒了完了糟了坏了]$", text
        ):
            text += "！"
        elif re.search(r"[吧啊呢]$", text):
            # 语气词可能是疑问也可能是感叹，根据上下文判断
            if "什么" in text or "怎么" in text or "哪" in text:
                text += "？"
            else:
                text += "。"
        else:
            text += "。"

    return text


def _filter_punctuation_only_segments(segments):
    """
    过滤掉只有标点符号的字幕分段
    """
    # 常见的中英文标点符号
    punctuation_pattern = r"^[\s\u3000\u00A0\u2000-\u200F\u2028-\u202F\u205F-\u206F\uFEFF\uFF00-\uFFEF\u3001-\u303F\uFF01-\uFF0F\uFF1A-\uFF20\uFF3B-\uFF40\uFF5B-\uFF65\u3008-\u300F\u3010-\u3011\u3014-\u301F\uFE30-\uFE4F\uFE10-\uFE1F\u2010-\u2027\u0021-\u002F\u003A-\u0040\u005B-\u0060\u007B-\u007E]*$"

    filtered_segments = []
    for segment in segments:
        text = segment.get("text", "").strip()
        # 如果文本不为空且不只包含标点符号，则保留该分段
        if text and not re.match(punctuation_pattern, text):
            filtered_segments.append(segment)

    return filtered_segments


def subtitle_transcribe(audio_path, prefix_output="", subtitle_model="paraformer"):
    # 2. 设置设备
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"当前使用设备: {device}")

    # 3. 预先清理GPU内存
    if device == "cuda":
        torch.cuda.empty_cache()
        # print(
        #     f"GPU内存使用情况: {torch.cuda.memory_allocated()/1024**3:.2f}GB / {torch.cuda.memory_reserved()/1024**3:.2f}GB"
        # )

    # 4. 调用WhisperX进行转录
    if subtitle_model == "whisperx":
        text_whth_imestamp = _subtitle_transcribe_with_whisperx(audio_path, device)
    else:
        text_whth_imestamp = _subtitle_transcribe_with_paraformer(audio_path, device)

    # 强制清理GPU内存
    if device == "cuda":
        torch.cuda.empty_cache()
    # 调用垃圾回收机制，强制Python解释器回收不再使用的对象，释放内存空间。
    gc.collect()
    print("已释放模型内存")

    # 根据时间戳间隔给文本添加标点符号
    text_whth_imestamp = _add_punctuation_by_timestamp(
        text_whth_imestamp, threshold=1000
    )
    # print(text_whth_imestamp)

    # 生成SRT格式字幕
    segments = _mark_srt(text_whth_imestamp)
    # print(segments)

    # 过滤掉只有标点符号的分段
    final_segments = _filter_punctuation_only_segments(segments)
    # print(final_segments)
    # raise "先暂停"
    cache_dir = get_cache_dir()

    # 同步保存为json文件，方便后续调用
    cache_filepath = os.path.join(cache_dir, f"{prefix_output}subtitle.json")
    _save_json(cache_filepath, final_segments)

    return cache_filepath, final_segments


def test(audio_path):
    prefix_output = "whisperx_"
    subtitle_model = "whisperx"
    subtitle_transcribe(audio_path, prefix_output, subtitle_model)

    prefix_output = "paraformer_"
    subtitle_model = "paraformer"
    subtitle_transcribe(audio_path, prefix_output, subtitle_model)
