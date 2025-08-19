import os
import sys
import io
import subprocess
import webrtcvad
import tempfile
import shutil
from .function import (
    get_cache_dir,
    get_ffmpeg_path,
    run_ffmpeg_command,
    get_configured_audiosegment,
)
from demucs.separate import main as separate_main

# 获取已配置的 AudioSegment
AudioSegment = get_configured_audiosegment()


def extract_audio_from_video(
    video_path: str, sample_rate: int = 16000, channels: int = 1
) -> str:
    """从视频文件中提取音频，使用统一的音频参数

    支持Windows、Linux和macOS系统

    Args:
        video_path (str): 视频文件路径
        sample_rate (int): 音频采样率，默认16000Hz（适合TTS）
        channels (int): 音频通道数，默认1（单声道）

    Returns:
        str: 提取的音频文件路径
    """
    # 生成音频文件名并保存到cache目录
    audio_file_path = os.path.join(get_cache_dir(), "audio.wav")

    if os.path.exists(audio_file_path):
        os.remove(audio_file_path)

    # 获取跨平台的ffmpeg路径
    ffmpeg_path = get_ffmpeg_path("ffmpeg")

    cmd = [
        ffmpeg_path,
        "-i",
        video_path,
        "-vn",  # 禁用视频录制
        "-acodec",
        "pcm_s16le",  # 音频编解码器
        "-ar",
        str(sample_rate),  # 统一采样率
        "-ac",
        str(channels),  # 统一通道数
        "-af",
        "volume=1.0",  # 标准化音量
        audio_file_path,
    ]
    # print(f"提取音频命令: {' '.join(cmd)}")

    # 执行ffmpeg命令
    try:
        run_ffmpeg_command(cmd)
        print(
            f"音频提取完成: {audio_file_path} (采样率: {sample_rate}Hz, 通道: {channels})"
        )
    except RuntimeError as e:
        raise RuntimeError(f"音频提取失败: {e}")

    return audio_file_path


def extract_high_quality_speech_segment(
    audio_file_path: str, segment_duration: int = 15, target_sample_rate: int = 16000
) -> str:
    """从音频文件中提取人声质量最高的语音片段，如果不足15秒就返回现有的

    Args:
        audio_file_path (str): 音频文件路径
        segment_duration (int): 最大需要提取的片段时长（秒），默认为15秒
        target_sample_rate (int): 目标采样率，默认16000Hz

    Returns:
        str: 提取的高质量人声片段文件路径，可能不足15秒但无空白
    """
    output_path = os.path.join(get_cache_dir(), "reference.wav")

    # 先判断音频的时长是否大于segment_duration
    print(f"开始处理音频文件: {audio_file_path}")
    print(f"检查文件是否存在: {os.path.exists(audio_file_path)}")
    if os.path.exists(audio_file_path):
        print(f"文件大小: {os.path.getsize(audio_file_path)} 字节")

    try:
        audio = AudioSegment.from_wav(audio_file_path)
        print(
            f"音频加载成功 - 时长: {len(audio)/1000:.2f}s, 采样率: {audio.frame_rate}Hz, 声道: {audio.channels}"
        )
    except Exception as e:
        print(f"音频加载失败: {e}")
        raise

    if len(audio) <= segment_duration * 1000:
        print(
            f"音频时长 {len(audio)/1000:.2f}s 小于等于 {segment_duration}s，直接复制并调整参数"
        )

        # 检查音频是否为空
        if len(audio) == 0:
            print("警告: 输入音频为空!")
            raise ValueError("输入音频文件为空")

        # 确保输出音频参数与主音频一致
        print(
            f"调整前: 采样率={audio.frame_rate}Hz, 声道={audio.channels}, 时长={len(audio)/1000:.2f}s"
        )
        audio = audio.set_frame_rate(target_sample_rate).set_channels(1)
        print(
            f"调整后: 采样率={audio.frame_rate}Hz, 声道={audio.channels}, 时长={len(audio)/1000:.2f}s"
        )

        # 导出音频
        print(f"导出音频到: {output_path}")
        audio.export(output_path, format="wav")

        # 验证导出的文件
        if os.path.exists(output_path):
            output_size = os.path.getsize(output_path)
            print(f"导出成功，文件大小: {output_size} 字节")
            if output_size == 0:
                print("错误: 导出的文件大小为0!")
                raise RuntimeError("导出的音频文件为空")
        else:
            print("错误: 导出文件不存在!")
            raise RuntimeError("音频导出失败")

        return output_path
    else:
        print(f"音频时长 {len(audio)/1000:.2f}s 大于 {segment_duration}s，进入截取阶段")

    # 加载音频文件并转换为适合VAD处理的格式（VAD需要16kHz）
    vad_audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)

    # 初始化VAD（敏感度等级3，最高）
    vad = webrtcvad.Vad(3)

    # 将音频分割为30ms的帧（VAD要求的帧长）
    frame_duration = 30  # 毫秒
    vad_sample_rate = 16000
    frame_samples = int(vad_sample_rate * frame_duration / 1000)  # 480个样本
    frame_byte_length = frame_samples * 2  # 16位音频，2字节/样本

    # 确保音频总长度是帧长的整数倍
    total_duration = len(vad_audio)
    num_frames = int(total_duration / frame_duration)
    vad_audio = vad_audio[: num_frames * frame_duration]

    frames = [
        vad_audio[i : i + frame_duration]
        for i in range(0, len(vad_audio), frame_duration)
    ]

    # 检测语音帧，记录帧索引
    voice_frame_indices = []
    for i, frame in enumerate(frames):
        # 将音频帧转换为字节数据
        frame_bytes = frame.raw_data

        # 检查帧大小是否正确
        if len(frame_bytes) != frame_byte_length:
            print(f"警告: 帧 {i} 大小不正确 ({len(frame_bytes)} 字节)，跳过处理")
            continue

        try:
            # 检测是否为语音帧（VAD使用16kHz采样率）
            if vad.is_speech(frame_bytes, vad_sample_rate):
                voice_frame_indices.append(i)
        except webrtcvad.Error as e:
            print(f"处理帧 {i} 时出错: {e}")
            continue

    # 如果没有检测到语音，返回原始音频的前segment_duration秒
    if not voice_frame_indices:
        print("未检测到语音，使用原始音频前段")
        result_audio = audio[: segment_duration * 1000]
        # 确保输出参数与目标一致
        result_audio = result_audio.set_frame_rate(target_sample_rate).set_channels(1)
        result_audio.export(output_path, format="wav")
        return output_path

    # 找出所有连续语音片段
    voice_segments = []
    current_segment_start = voice_frame_indices[0]
    current_segment_length = 1

    for i in range(1, len(voice_frame_indices)):
        if voice_frame_indices[i] == voice_frame_indices[i - 1] + 1:
            current_segment_length += 1
        else:
            # 保存当前片段
            start_time = current_segment_start * frame_duration
            end_time = (current_segment_start + current_segment_length) * frame_duration
            voice_segments.append({
                'start': start_time,
                'end': end_time,
                'duration': end_time - start_time
            })
            # 开始新的片段
            current_segment_start = voice_frame_indices[i]
            current_segment_length = 1

    # 添加最后一个片段
    start_time = current_segment_start * frame_duration
    end_time = (current_segment_start + current_segment_length) * frame_duration
    voice_segments.append({
        'start': start_time,
        'end': end_time,
        'duration': end_time - start_time
    })

    # 找出最长的连续语音片段
    if voice_segments:
        longest_segment = max(voice_segments, key=lambda x: x['duration'])
        
        # 如果最长片段超过15秒，截取前15秒
        if longest_segment['duration'] >= segment_duration * 1000:
            start_ms = longest_segment['start']
            end_ms = start_ms + segment_duration * 1000
            collected_audio = audio[start_ms:end_ms]
            print(f"截取最长片段前15秒: {start_ms}ms - {end_ms}ms")
        else:
            # 如果不足15秒，直接返回整个片段
            start_ms = longest_segment['start']
            end_ms = longest_segment['end']
            collected_audio = audio[start_ms:end_ms]
            print(f"语音片段不足15秒，返回现有内容: {start_ms}ms - {end_ms}ms (时长: {len(collected_audio)/1000:.1f}s)")
    else:
        # 如果没有连续片段，合并所有语音帧
        voice_frames = [frames[i] for i in voice_frame_indices]
        collected_audio = sum(voice_frames, AudioSegment.empty())
        print(f"合并所有语音帧，时长: {len(collected_audio)/1000:.1f}s")

    # 确保输出音频参数与目标一致
    collected_audio = collected_audio.set_frame_rate(target_sample_rate).set_channels(1)

    # 导出高质量语音片段到cache目录
    collected_audio.export(output_path, format="wav")

    print(
        f"参考音频提取完成: {output_path} (采样率: {target_sample_rate}Hz, 时长: {len(collected_audio)/1000:.1f}s)"
    )
    return output_path


def separate_vocals_from_audio(
    audio_path: str, method: str = "demucs", output_path: str = None
) -> str:
    """
    从音频中分离人声，去除背景音乐

    Args:
        audio_path (str): 输入音频文件路径
        method (str): 分离方法，支持 "demucs", "spleeter", "simple"
        output_path (str): 输出文件路径，如果为None则使用默认路径

    Returns:
        str: 分离后的人声音频文件路径
    """
    if output_path is None:
        cache_dir = get_cache_dir()
        vocals_path = os.path.join(cache_dir, "vocals.wav")
    else:
        vocals_path = output_path

    if method == "demucs":
        return _separate_with_demucs(audio_path, vocals_path)
    elif method == "spleeter":
        return _separate_with_spleeter(audio_path, vocals_path)
    elif method == "simple":
        return _separate_with_simple_method(audio_path, vocals_path)
    else:
        raise ValueError(f"不支持的分离方法: {method}")


def _separate_with_demucs(audio_path: str, output_path: str) -> str:
    """
    使用demucs进行音频分离
    """
    try:
        print("正在使用demucs分离人声...")

        # 方法1: 尝试使用demucs的Python API
        try:
            # print("尝试使用demucs Python API...")

            # 导入必要的模块

            # 创建临时目录
            with tempfile.TemporaryDirectory() as temp_dir:
                # 构造demucs.separate的参数
                old_argv = sys.argv
                old_stdout = sys.stdout
                old_stderr = sys.stderr

                try:
                    # 重定向输出以避免打印过多信息
                    sys.stdout = io.StringIO()
                    sys.stderr = io.StringIO()

                    # 设置命令行参数
                    sys.argv = [
                        "demucs.separate",
                        "--two-stems",
                        "vocals",
                        "-n",
                        "htdemucs",
                        "-o",
                        temp_dir,
                        audio_path,
                    ]

                    print("执行demucs分离...")
                    separate_main()

                    # 恢复输出
                    sys.stdout = old_stdout
                    sys.stderr = old_stderr

                    print("demucs分离完成，查找输出文件...")

                    # 查找生成的人声文件
                    audio_name = os.path.splitext(os.path.basename(audio_path))[0]

                    # 可能的文件路径
                    possible_paths = [
                        os.path.join(temp_dir, "htdemucs", audio_name, "vocals.wav"),
                        os.path.join(
                            temp_dir, "separated", "htdemucs", audio_name, "vocals.wav"
                        ),
                        os.path.join(temp_dir, audio_name, "vocals.wav"),
                        os.path.join(temp_dir, "vocals.wav"),
                    ]

                    vocals_file = None
                    for path in possible_paths:
                        if os.path.exists(path):
                            vocals_file = path
                            print(f"找到人声文件: {path}")
                            break

                    if vocals_file:
                        # 复制到目标位置
                        shutil.copy2(vocals_file, output_path)
                        print(f"demucs Python API分离完成: {output_path}")
                        return output_path
                    else:
                        print("未找到输出文件，列出目录内容:")
                        for root, dirs, files in os.walk(temp_dir):
                            level = root.replace(temp_dir, "").count(os.sep)
                            indent = " " * 2 * level
                            print(f"{indent}{os.path.basename(root)}/")
                            subindent = " " * 2 * (level + 1)
                            for file in files:
                                print(f"{subindent}{file}")
                        raise RuntimeError("未找到分离后的人声文件")

                finally:
                    # 确保恢复原始状态
                    sys.argv = old_argv
                    sys.stdout = old_stdout
                    sys.stderr = old_stderr

        except Exception as e:
            print(f"demucs Python API分离失败: {e}")
            print("尝试命令行方式...")

        # 方法2: 尝试命令行方式
        with tempfile.TemporaryDirectory() as temp_dir:
            # 尝试不同的demucs调用方式
            possible_commands = [
                # 方式1: 使用当前venv的python
                [
                    sys.executable,  # 使用当前Python解释器
                    "-m",
                    "demucs.separate",
                    "--two-stems",
                    "vocals",
                    "-n",
                    "htdemucs",
                    "-o",
                    temp_dir,
                    audio_path,
                ],
                # 方式2: 尝试不指定模型
                [
                    sys.executable,
                    "-m",
                    "demucs.separate",
                    "--two-stems",
                    "vocals",
                    "-o",
                    temp_dir,
                    audio_path,
                ],
                # 方式3: 尝试直接调用demucs脚本
                ["demucs", "--two-stems", "vocals", "-o", temp_dir, audio_path],
            ]

            for i, cmd in enumerate(possible_commands):
                try:
                    print(f"尝试命令方式 {i+1}: {' '.join(cmd)}")
                    result = subprocess.run(
                        cmd, capture_output=True, text=True, timeout=300
                    )  # 5分钟超时

                    if result.returncode == 0:
                        print("命令执行成功，查找输出文件...")

                        # 查找生成的人声文件
                        audio_name = os.path.splitext(os.path.basename(audio_path))[0]

                        # 可能的文件路径
                        possible_paths = [
                            os.path.join(
                                temp_dir, "htdemucs", audio_name, "vocals.wav"
                            ),
                            os.path.join(
                                temp_dir,
                                "separated",
                                "htdemucs",
                                audio_name,
                                "vocals.wav",
                            ),
                            os.path.join(temp_dir, audio_name, "vocals.wav"),
                            os.path.join(temp_dir, "vocals.wav"),
                        ]

                        vocals_file = None
                        for path in possible_paths:
                            if os.path.exists(path):
                                vocals_file = path
                                break

                        if vocals_file:
                            # 复制到目标位置
                            shutil.copy2(vocals_file, output_path)
                            print(f"demucs命令行分离完成: {output_path}")
                            return output_path
                        else:
                            print("未找到输出文件，列出目录内容:")
                            for root, dirs, files in os.walk(temp_dir):
                                level = root.replace(temp_dir, "").count(os.sep)
                                indent = " " * 2 * level
                                print(f"{indent}{os.path.basename(root)}/")
                                subindent = " " * 2 * (level + 1)
                                for file in files:
                                    print(f"{subindent}{file}")
                    else:
                        print(f"命令失败 (返回码: {result.returncode})")
                        print(f"错误输出: {result.stderr}")
                        print(f"标准输出: {result.stdout}")

                except FileNotFoundError:
                    print(f"命令 {i+1} 不存在")
                except subprocess.TimeoutExpired:
                    print(f"命令 {i+1} 超时")
                except Exception as e:
                    print(f"命令 {i+1} 异常: {e}")

            raise RuntimeError("所有demucs调用方式都失败了")

    except Exception as e:
        print(f"demucs分离失败: {e}")
        print("尝试使用简单方法...")
        return _separate_with_simple_method(audio_path, output_path)

    return output_path


def _separate_with_spleeter(audio_path: str, output_path: str) -> str:
    """
    使用spleeter进行音频分离
    """
    try:
        print("正在使用spleeter分离人声...")

        with tempfile.TemporaryDirectory() as temp_dir:
            cmd = [
                "spleeter",
                "separate",
                "-p",
                "spleeter:2stems-16kHz",  # 使用2stems模型
                "-o",
                temp_dir,
                audio_path,
            ]

            # print(f"执行命令: {' '.join(cmd)}")
            result = subprocess.run(cmd, capture_output=True, text=True)

            if result.returncode != 0:
                print(f"spleeter执行失败: {result.stderr}")
                raise RuntimeError("spleeter分离失败")

            # 查找生成的人声文件
            audio_name = os.path.splitext(os.path.basename(audio_path))[0]
            vocals_file = os.path.join(temp_dir, audio_name, "vocals.wav")

            if not os.path.exists(vocals_file):
                raise RuntimeError(f"未找到分离后的人声文件: {vocals_file}")

            # 复制到目标位置
            shutil.copy2(vocals_file, output_path)
            print(f"人声分离完成: {output_path}")

    except Exception as e:
        print(f"spleeter分离失败: {e}")
        print("尝试使用简单方法...")
        return _separate_with_simple_method(audio_path, output_path)

    return output_path


def _separate_with_simple_method(audio_path: str, output_path: str) -> str:
    """
    使用简单的频谱减法进行人声增强
    这是一个备用方案，当专业工具不可用时使用
    """
    try:
        print("正在使用简单方法进行人声增强...")

        # 加载音频
        audio = AudioSegment.from_wav(audio_path)

        # 如果是立体声，尝试中央声道提取
        if audio.channels == 2:
            # 将立体声转换为单声道，使用中央声道提取
            # 这种方法对于中央定位的人声有一定效果
            left = audio.split_to_mono()[0]
            right = audio.split_to_mono()[1]

            # 简单的中央声道提取：左声道 - 右声道的反相
            # 这会保留中央的人声，减少两侧的伴奏
            vocals = left.overlay(right.invert_phase())

            # 增强人声频段（通常在300Hz-3400Hz）
            # 这里使用简单的音量调整
            vocals = vocals + 3  # 增加3dB

        else:
            # 单声道音频，应用简单的滤波
            vocals = audio

            # 应用高通滤波器，去除低频背景音
            # 使用ffmpeg进行滤波
            temp_input = os.path.join(get_cache_dir(), "temp_input.wav")
            temp_output = os.path.join(get_cache_dir(), "temp_filtered.wav")

            vocals.export(temp_input, format="wav")

            # 使用跨平台的ffmpeg路径
            ffmpeg_path = get_ffmpeg_path("ffmpeg")
            cmd = [
                ffmpeg_path,
                "-i",
                temp_input,
                "-af",
                "highpass=f=200,lowpass=f=3400,volume=1.2",  # 带通滤波 + 音量增强
                "-y",
                temp_output,
            ]

            try:
                run_ffmpeg_command(cmd)
                vocals = AudioSegment.from_wav(temp_output)
            except RuntimeError as e:
                print(f"ffmpeg滤波处理失败: {e}，使用原始音频")
                vocals = audio
            finally:
                # 清理临时文件
                if os.path.exists(temp_input):
                    os.remove(temp_input)
                if os.path.exists(temp_output):
                    os.remove(temp_output)

        # 确保输出格式一致
        vocals = vocals.set_frame_rate(16000).set_channels(1)
        vocals.export(output_path, format="wav")

        print(f"简单人声增强完成: {output_path}")

    except Exception as e:
        print(f"简单方法也失败了: {e}")
        # 最后的备用方案：直接复制原文件
        shutil.copy2(audio_path, output_path)
        print("使用原始音频文件")

    return output_path
