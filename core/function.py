import os
import subprocess
import platform


def configure_pydub():
    """
    配置 pydub 使用项目的 ffmpeg 路径
    这个函数应该在使用 pydub 之前调用
    """
    try:
        from pydub import AudioSegment
        import pydub.utils

        # 设置环境变量，确保 pydub 能找到 ffmpeg
        ffmpeg_dir = os.path.dirname(get_ffmpeg_path("ffmpeg"))
        current_path = os.environ.get("PATH", "")
        if ffmpeg_dir not in current_path:
            os.environ["PATH"] = ffmpeg_dir + os.pathsep + current_path

        # 重写 pydub 的 which 函数，优先使用项目的 ffmpeg 路径
        if not hasattr(pydub.utils, "_original_which"):
            pydub.utils._original_which = pydub.utils.which

            def custom_which(program):
                """自定义的 which 函数，优先使用项目的 ffmpeg 路径"""
                if program in ["ffmpeg", "ffmpeg.exe"]:
                    return get_ffmpeg_path("ffmpeg")
                elif program in ["ffprobe", "ffprobe.exe"]:
                    return get_ffmpeg_path("ffprobe")
                elif program in ["ffplay", "ffplay.exe"]:
                    return get_ffmpeg_path("ffplay")
                else:
                    return pydub.utils._original_which(program)

            pydub.utils.which = custom_which

        return True
    except ImportError:
        print("警告: pydub 未安装，跳过配置")
        return False


def get_configured_audiosegment():
    """
    获取已配置的 AudioSegment 类
    这是使用 pydub 的推荐方式
    """
    configure_pydub()
    from pydub import AudioSegment

    return AudioSegment


def get_cache_dir():
    """cache项目获取"""
    import os

    # 获取项目根目录下的cache文件夹路径
    cache_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "cache")

    # 确保cache目录存在
    os.makedirs(cache_dir, exist_ok=True)

    return cache_dir


def clear_cache():
    """清理cache目录"""
    cache_dir = get_cache_dir()
    for file in os.listdir(cache_dir):
        os.remove(os.path.join(cache_dir, file))


def get_ffmpeg_path(tool="ffmpeg"):
    """
    根据操作系统获取ffmpeg/ffprobe工具的路径

    Args:
        tool (str): 工具名称，可选 "ffmpeg", "ffprobe", "ffplay"

    Returns:
        str: 工具的完整路径或可执行文件名
    """
    system = platform.system().lower()

    if system == "windows":
        # Windows系统使用项目bin目录下的可执行文件
        exe_name = f"{tool}.exe"
        tool_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "bin", exe_name
        )
        # 如果项目bin目录下没有，尝试使用系统PATH中的工具
        if not os.path.exists(tool_path):
            tool_path = exe_name
    else:
        # Linux和macOS系统优先使用系统安装的工具
        tool_path = tool

        # 检查系统是否安装了该工具
        try:
            subprocess.run(
                [tool_path, "-version"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
        except (subprocess.CalledProcessError, FileNotFoundError):
            # 如果系统没有安装，检查项目bin目录是否有对应版本
            if system == "linux":
                linux_tool = os.path.join(
                    os.path.dirname(os.path.dirname(__file__)), "bin", f"{tool}-linux"
                )
                if os.path.exists(linux_tool):
                    tool_path = linux_tool
                    # 确保有执行权限
                    os.chmod(tool_path, 0o755)
                else:
                    tool_path = tool  # 保持原样，后续错误处理会提示用户安装
            elif system == "darwin":  # macOS
                mac_tool = os.path.join(
                    os.path.dirname(os.path.dirname(__file__)), "bin", f"{tool}-mac"
                )
                if os.path.exists(mac_tool):
                    tool_path = mac_tool
                    os.chmod(tool_path, 0o755)
                else:
                    tool_path = tool
            else:
                tool_path = tool

    return tool_path


def run_ffmpeg_command(args, timeout=3600):
    """
    执行ffmpeg命令，自动处理跨平台兼容性和错误处理

    Args:
        args (list): ffmpeg命令参数列表
        timeout (int): 命令超时时间（秒）

    Returns:
        subprocess.CompletedProcess: 命令执行结果

    Raises:
        RuntimeError: 当命令执行失败时
    """
    system = platform.system().lower()

    # 获取ffmpeg路径
    if args and args[0] in ["ffmpeg", "ffmpeg.exe"]:
        ffmpeg_path = get_ffmpeg_path("ffmpeg")
        args[0] = ffmpeg_path
    elif args and args[0] in ["ffprobe", "ffprobe.exe"]:
        ffprobe_path = get_ffmpeg_path("ffprobe")
        args[0] = ffprobe_path
    elif args and args[0] in ["ffplay", "ffplay.exe"]:
        ffplay_path = get_ffmpeg_path("ffplay")
        args[0] = ffplay_path

    try:
        # print(f"执行命令: {' '.join(args)}")
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, check=True
        )
        return result
    except subprocess.CalledProcessError as e:
        error_msg = f"命令执行失败: {' '.join(args)}\n"
        error_msg += f"返回码: {e.returncode}\n"
        if e.stderr:
            error_msg += f"错误输出: {e.stderr}"
        raise RuntimeError(error_msg)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"命令执行超时: {' '.join(args)}")
    except FileNotFoundError as e:
        if system == "windows":
            raise RuntimeError(
                f"未找到{args[0]}，请确保已安装ffmpeg并将其添加到系统PATH\n"
                f"或者将{args[0]}放入项目bin目录"
            )
        else:
            tool_name = os.path.basename(args[0])
            raise RuntimeError(
                f"未找到{tool_name}命令，请使用以下命令安装:\n"
                f"Ubuntu/Debian: sudo apt install ffmpeg\n"
                f"CentOS/RHEL: sudo yum install ffmpeg\n"
                f"macOS: brew install ffmpeg"
            )


def detect_subtitle_type(video_path: str) -> dict:
    """检测视频中的字幕类型

    Args:
        video_path (str): 输入视频文件路径

    Returns:
        dict: 包含字幕类型信息的字典
            - has_soft_subtitle: 是否有软字幕
            - has_hard_subtitle: 是否有硬字幕（烧录字幕）
            - subtitle_streams: 字幕流数量
    """
    ffprobe_path = get_ffmpeg_path("ffprobe")

    # 检测字幕流
    cmd = [
        ffprobe_path,
        "-v",
        "error",
        "-select_streams",
        "s",
        "-show_entries",
        "stream=codec_type",
        "-of",
        "csv=p=0",
        video_path,
    ]

    subtitle_streams = 0
    has_soft_subtitle = False

    try:
        result = run_ffmpeg_command(cmd)
        subtitle_streams = (
            len(result.stdout.strip().split("\n")) if result.stdout.strip() else 0
        )
        has_soft_subtitle = subtitle_streams > 0

    except RuntimeError:
        # 如果检测字幕流失败，假设没有软字幕
        pass

    # 检测视频流信息（用于判断是否有硬字幕）
    cmd = [
        ffprobe_path,
        "-v",
        "error",
        "-show_entries",
        "stream=codec_type",
        "-of",
        "csv=p=0",
        video_path,
    ]

    has_hard_subtitle = False
    try:
        result = run_ffmpeg_command(cmd)
        # 如果视频中有视频流但没有字幕流，可能存在硬字幕
        video_streams = result.stdout.count("video")
        has_hard_subtitle = video_streams > 0 and not has_soft_subtitle

    except RuntimeError:
        pass

    return {
        "has_soft_subtitle": has_soft_subtitle,
        "has_hard_subtitle": has_hard_subtitle,
        "subtitle_streams": subtitle_streams,
    }


def remove_audio_and_subtitles_from_video(
    video_path: str, video_extension: str
) -> tuple:
    """从视频文件中删除音频和字幕，只保留视频流

    Args:
        video_path (str): 输入视频文件路径

    Returns:
        tuple: (处理后的无音频无字幕视频文件路径, 字幕类型信息)
            - 第一个元素：处理后的视频文件路径
            - 第二个元素：字典，包含字幕类型信息
                - has_soft_subtitle: 是否有软字幕
                - has_hard_subtitle: 是否有硬字幕
                - should_add_subtitle: 是否应该在后续合并时添加字幕
    """
    # 首先检测字幕类型
    subtitle_info = detect_subtitle_type(video_path)

    # 生成输出文件名并保存到cache目录
    output_path = os.path.join(get_cache_dir(), f"video_only{video_extension}")

    # 如果输出文件已存在，先删除
    if os.path.exists(output_path):
        os.remove(output_path)

    # 使用跨平台的ffmpeg路径
    ffmpeg_path = get_ffmpeg_path("ffmpeg")

    cmd = [
        ffmpeg_path,
        "-i",
        video_path,
        "-c:v",
        "copy",  # 复制视频流，不重新编码
        "-an",  # 删除音频流
        "-sn",  # 删除字幕流
        output_path,
    ]

    print(f"正在删除视频的音频和字幕...")
    print(
        f"检测到的字幕信息: 软字幕={subtitle_info['has_soft_subtitle']}, 硬字幕={subtitle_info['has_hard_subtitle']}"
    )
    # print(f"ffmpeg命令: {' '.join(cmd)}")

    try:
        # 执行ffmpeg命令
        result = run_ffmpeg_command(cmd)
        print(f"成功删除音频和字幕，输出文件: {output_path}")

        # 确定是否应该在后续合并时添加字幕
        # 如果有硬字幕，不需要再添加字幕；如果是软字幕或无字幕，可以添加字幕
        subtitle_info["should_add_subtitle"] = not subtitle_info["has_hard_subtitle"]

        return output_path, subtitle_info

    except RuntimeError as e:
        raise RuntimeError(f"视频处理失败: {e}")


def get_video_duration(video_path: str) -> float:
    """获取视频文件的总时长（秒）

    Args:
        video_path (str): 输入视频文件路径

    Returns:
        float: 视频总时长（秒）
    """
    # 使用跨平台的ffprobe路径
    ffprobe_path = get_ffmpeg_path("ffprobe")

    cmd = [
        ffprobe_path,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        video_path,
    ]

    try:
        # 执行ffprobe命令
        result = run_ffmpeg_command(cmd)

        # 解析时长
        duration_str = result.stdout.strip()
        if duration_str:
            return float(duration_str)
        else:
            raise RuntimeError("无法获取视频时长")

    except RuntimeError as e:
        raise RuntimeError(f"获取视频时长失败: {e}")


def merge_audio_and_subtitles_to_video(
    video_path: str, audio_path: str, subtitle_path: str, output_path: str = None
) -> str:
    """将音频和字幕合并到视频文件中（硬字幕）

    Args:
        video_path (str): 输入视频文件路径（无音频无字幕的视频）
        audio_path (str): 音频文件路径
        subtitle_path (str): 字幕文件路径（.srt格式）
        output_path (str): 输出文件路径，如果为None则自动生成

    Returns:
        str: 合并后的视频文件路径
    """
    # 如果没有指定输出路径，自动生成
    if output_path is None:
        video_extension = os.path.splitext(video_path)[1]
        output_path = os.path.join(get_cache_dir(), f"video_final{video_extension}")

    # 如果输出文件已存在，先删除
    if os.path.exists(output_path):
        os.remove(output_path)

    # 使用跨平台的ffmpeg路径
    ffmpeg_path = get_ffmpeg_path("ffmpeg")

    # print("subtitle_path: ", subtitle_path)
    # 对字幕路径进行转义处理，确保在ffmpeg命令中正确使用
    escaped_subtitle_path = subtitle_path.replace("\\", "\\\\").replace(":", "\\:")
    escaped_subtitle_path = "subtitles='" + escaped_subtitle_path + "'"
    # print("escaped_subtitle_path: ", escaped_subtitle_path)

    cmd = [
        ffmpeg_path,
        "-i",
        video_path,  # 输入视频（无音频）
        "-i",
        audio_path,  # 输入音频
        "-vf",
        escaped_subtitle_path,  # 将字幕硬编码到视频中
        "-c:v",
        "libx264",  # 视频编码为H.264
        "-c:a",
        "aac",  # 音频编码为AAC
        "-b:a",
        "128k",  # 音频比特率
        "-map",
        "0:v:0",  # 映射第一个输入的视频流
        "-map",
        "1:a:0",  # 映射第二个输入的音频流
        output_path,
    ]

    print(f"正在将音频和字幕硬编码到视频...")
    # print(f"ffmpeg命令: {' '.join(cmd)}")

    try:
        # 执行ffmpeg命令
        run_ffmpeg_command(cmd)
        print(f"成功将音频和字幕硬编码到视频，输出文件: {output_path}")
        return output_path

    except RuntimeError as e:
        raise RuntimeError(f"视频合并失败: {e}")


def merge_audio_only_to_video(
    video_path: str, audio_path: str, output_path: str = None
) -> str:
    """仅将音频合并到视频文件中（不添加字幕）

    Args:
        video_path (str): 输入视频文件路径（无音频无字幕的视频）
        audio_path (str): 音频文件路径
        output_path (str): 输出文件路径，如果为None则自动生成

    Returns:
        str: 合并后的视频文件路径
    """
    # 如果没有指定输出路径，自动生成
    if output_path is None:
        video_extension = os.path.splitext(video_path)[1]
        output_path = os.path.join(get_cache_dir(), f"video_final{video_extension}")

    # 如果输出文件已存在，先删除
    if os.path.exists(output_path):
        os.remove(output_path)

    # 使用跨平台的ffmpeg路径
    ffmpeg_path = get_ffmpeg_path("ffmpeg")

    cmd = [
        ffmpeg_path,
        "-i",
        video_path,  # 输入视频（无音频）
        "-i",
        audio_path,  # 输入音频
        "-c:v",
        "copy",  # 复制视频流，不重新编码
        "-c:a",
        "aac",  # 音频编码为AAC
        "-b:a",
        "128k",  # 音频比特率
        "-map",
        "0:v:0",  # 映射第一个输入的视频流
        "-map",
        "1:a:0",  # 映射第二个输入的音频流
        output_path,
    ]

    print(f"正在合并音频到视频...")
    # print(f"ffmpeg命令: {' '.join(cmd)}")

    try:
        # 执行ffmpeg命令
        run_ffmpeg_command(cmd)
        print(f"成功合并音频，输出文件: {output_path}")
        return output_path

    except RuntimeError as e:
        raise RuntimeError(f"音频合并失败: {e}")
