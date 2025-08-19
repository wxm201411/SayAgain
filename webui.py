import gradio as gr
import os
import sys
import traceback


# 获取当前文件所在目录
current_dir = os.path.dirname(os.path.abspath(__file__))
# 将当前目录添加到Python路径
if current_dir not in sys.path:
    sys.path.append(current_dir)

# 导入主要处理模块
from main_process import generate_subtitle_step, generate_video_step
from core.subtitle_edit import (
    load_subtitle_data,
    batch_replace_text,
    delete_selected_row,
    save_and_refresh_subtitle,
)

# 创建临时目录用于存储上传的文件
TEMP_DIR = os.path.join(current_dir, "temp")
os.makedirs(TEMP_DIR, exist_ok=True)

import threading
import time


class RealTimeLogger:
    """实时日志记录器"""

    def __init__(self):
        self.content = ""

    def write(self, text):
        self.content += text

    def flush(self):
        pass

    def get_content(self):
        return self.content


def generate_subtitle(video_path, reference_audio, subtitle_model):
    """
    生成字幕（第一步）
    参数:
        video_path: 视频文件路径
        reference_audio: 参考音频文件路径
        subtitle_model: 字幕模型名称
    """
    if not video_path:
        yield "错误: 请上传视频文件"
        return

    try:
        # 创建实时日志记录器
        logger = RealTimeLogger()
        old_stdout = sys.stdout

        result = {"error": None, "finished": False}

        def run_process():
            try:
                # 在处理线程中重定向输出
                sys.stdout = logger

                prompt_text = generate_subtitle_step(
                    video_path=video_path,
                    reference_audio=reference_audio,
                    subtitle_model=subtitle_model,
                )
                # 保存prompt_text到全局变量，供generate_video_step使用
                import main_process
                main_process._prompt_text = prompt_text
            except Exception as e:
                result["error"] = f"字幕生成失败: {str(e)}\n{traceback.format_exc()}"
            finally:
                # 恢复标准输出
                sys.stdout = old_stdout
                result["finished"] = True

        # 启动处理线程
        process_thread = threading.Thread(target=run_process)
        process_thread.start()

        # 初始输出
        yield "开始生成字幕...\n"

        # 实时更新输出
        last_content = ""
        while not result["finished"]:
            current_content = logger.get_content()
            if current_content != last_content:
                last_content = current_content
                yield f"开始生成字幕...\n{current_content}"
            time.sleep(0.3)  # 每0.3秒检查一次更新

        # 等待线程完成
        process_thread.join()

        # 获取最终输出
        final_content = logger.get_content()

        # 检查是否有错误
        if result["error"]:
            yield f"开始生成字幕...\n{final_content}\n{result['error']}"
            return

        yield f"开始生成字幕...\n{final_content}\n字幕生成完成！请在右侧字幕编辑器中检查和调整字幕内容，然后点击'生成视频'按钮。"

    except Exception as e:
        # 确保恢复标准输出
        sys.stdout = old_stdout
        yield f"发生异常: {str(e)}\n{traceback.format_exc()}"


def generate_final_video(video_path, hard_subtitle):
    """
    生成最终视频（第二步）
    参数:
        video_path: 视频文件路径
        hard_subtitle: 是否输出硬字幕
    返回:
        处理后的视频文件路径
    """
    if not video_path:
        yield None, "错误: 请先上传视频文件"
        return

    try:
        # 创建实时日志记录器
        logger = RealTimeLogger()
        old_stdout = sys.stdout

        result = {"final_video": None, "error": None, "finished": False}

        def run_process():
            try:
                # 在处理线程中重定向输出
                sys.stdout = logger

                import main_process
                prompt_text = getattr(main_process, '_prompt_text', '')
                result["final_video"] = generate_video_step(
                    video_path=video_path, 
                    prompt_text=prompt_text,
                    hard_subtitle=hard_subtitle
                )
            except Exception as e:
                result["error"] = f"视频生成失败: {str(e)}\n{traceback.format_exc()}"
            finally:
                # 恢复标准输出
                sys.stdout = old_stdout
                result["finished"] = True

        # 启动处理线程
        process_thread = threading.Thread(target=run_process)
        process_thread.start()

        # 初始输出
        yield None, "开始生成视频...\n"

        # 实时更新输出
        last_content = ""
        while not result["finished"]:
            current_content = logger.get_content()
            if current_content != last_content:
                last_content = current_content
                yield None, f"开始生成视频...\n{current_content}"
            time.sleep(0.3)  # 每0.3秒检查一次更新

        # 等待线程完成
        process_thread.join()

        # 获取最终输出
        final_content = logger.get_content()

        # 检查是否有错误
        if result["error"]:
            yield None, f"开始生成视频...\n{final_content}\n{result['error']}"
            return

        # 检查输出视频是否存在
        final_video = result["final_video"]
        if not final_video or not os.path.exists(final_video):
            yield None, f"开始生成视频...\n{final_content}\n错误: 未找到处理后的视频文件"
            return

        yield final_video, f"开始生成视频...\n{final_content}\n视频生成成功!"

    except Exception as e:
        # 确保恢复标准输出
        sys.stdout = old_stdout
        yield None, f"发生异常: {str(e)}\n{traceback.format_exc()}"


def create_interface():
    """创建Gradio界面"""
    with gr.Blocks(
        title="视频处理工具",
        css="""
    .audio-block {
        height: 205px !important;
        max-height: 205px !important;
    }
    .audio-block .audio-container {
        height: 165px !important;
        max-height: 165px !important;
    }
    """,
    ) as interface:
        gr.Markdown("# 视频处理工具")
        gr.Markdown(
            "上传视频，可选上传克隆音频和选择字幕识别模型，然后点击'开始处理'按钮"
        )

        with gr.Row():
            with gr.Column(scale=1):
                video_input = gr.Video(label="上传视频 (必填)", format="mp4")

                # 高级设置区域（默认隐藏）
                with gr.Row(visible=False) as advanced_settings:
                    reference_audio = gr.Audio(
                        label="上传克隆音频 (选填，为空时默认从视频中提取音频)",
                        type="filepath",
                        elem_classes=["audio-block"],
                    )
                    with gr.Column():
                        subtitle_model = gr.Radio(
                            choices=["paraformer", "whisper"],
                            label="字幕识别模型",
                            value="paraformer",
                            info="选择用于生成字幕的模型",
                        )
                        hard_subtitle = gr.Radio(
                            choices=["是", "否"],
                            label="是否输出硬字幕",
                            value="是",
                            info="选择是否将字幕直接渲染到视频上",
                        )

                status_message = gr.Textbox(label="处理状态", lines=5)

                # 按钮行
                with gr.Row():
                    generate_subtitle_btn = gr.Button("生成字幕", variant="primary")
                    generate_video_btn = gr.Button(
                        "生成视频", variant="secondary", interactive=False
                    )
                    advanced_btn = gr.Button("高级设置")

            with gr.Column(scale=1):
                output_video = gr.Video(label="处理后的视频")

                # 字幕编辑器
                with gr.Group():
                    gr.Markdown("### 字幕编辑器")

                    # 字幕列表显示和编辑
                    gr.Markdown(
                        "**使用说明：** 序号、开始时间、结束时间由程序自动管理，只需编辑字幕内容列。添加新行后，点击保存会自动计算时间。"
                    )
                    subtitle_editor = gr.Dataframe(
                        headers=["序号", "开始", "结束", "字幕内容"],
                        datatype=["number", "number", "number", "str"],
                        interactive=True,
                        wrap=True,
                        column_widths=["10%", "10%", "10%", "70%"],
                        col_count=(4, "fixed"),
                    )

                    # 字幕操作按钮
                    with gr.Row():
                        save_subtitle_btn = gr.Button("保存字幕修改", variant="primary")
                        batch_replace_btn = gr.Button("批量替换")
                        delete_rows_btn = gr.Button("删除选中行", visible=False)

                    # 批量替换弹窗
                    with gr.Row(visible=False) as replace_modal:
                        with gr.Column():
                            with gr.Row():
                                find_text = gr.Textbox(
                                    label="查找文本",
                                    placeholder="输入要替换的文本",
                                    scale=1,
                                )
                                replace_text = gr.Textbox(
                                    label="替换为",
                                    placeholder="输入替换后的文本",
                                    scale=1,
                                )
                            with gr.Row():
                                confirm_replace_btn = gr.Button(
                                    "确认替换", variant="primary"
                                )
                                cancel_replace_btn = gr.Button("取消")

        # 创建状态变量来跟踪选中的行
        selected_row_state = gr.State(value=None)
        # 创建状态变量来跟踪批量替换弹窗的显示状态
        replace_modal_state = gr.State(value=False)
        # 创建状态变量来跟踪高级设置的显示状态
        advanced_settings_state = gr.State(value=False)

        # 生成字幕按钮事件
        def generate_subtitle_wrapper(video_path, reference_audio, subtitle_model):
            """生成字幕的包装函数"""
            # 开始生成字幕时，按钮变为loading状态
            yield "开始生成字幕...", [], gr.update(
                value="生成中...", interactive=False
            ), gr.update(interactive=False)

            for status in generate_subtitle(
                video_path, reference_audio, subtitle_model
            ):
                # 生成过程中不加载字幕数据
                yield status, [], gr.update(
                    value="生成中...", interactive=False
                ), gr.update(interactive=False)

            # 生成完成后恢复按钮状态并启用生成视频按钮，同时加载字幕数据
            final_subtitle_data = load_subtitle_data()
            yield status, final_subtitle_data, gr.update(
                value="生成字幕", interactive=True
            ), gr.update(interactive=True)

        generate_subtitle_btn.click(
            fn=generate_subtitle_wrapper,
            inputs=[video_input, reference_audio, subtitle_model],
            outputs=[
                status_message,
                subtitle_editor,
                generate_subtitle_btn,
                generate_video_btn,
            ],
        )

        # 生成视频按钮事件
        def generate_video_wrapper(video_path, hard_subtitle):
            """生成视频的包装函数"""
            # 开始生成视频时，按钮变为loading状态
            yield None, "开始生成视频...", gr.update(
                value="生成中...", interactive=False
            )

            for output_video, status in generate_final_video(video_path, hard_subtitle):
                # 生成过程中保持按钮为loading状态
                yield output_video, status, gr.update(
                    value="生成中...", interactive=False
                )

            # 生成完成后恢复按钮状态
            yield output_video, status, gr.update(value="生成视频", interactive=True)

        generate_video_btn.click(
            fn=generate_video_wrapper,
            inputs=[video_input, hard_subtitle],
            outputs=[output_video, status_message, generate_video_btn],
        )

        # 处理表格选择事件
        def on_select(evt: gr.SelectData):
            """当用户点击表格单元格时触发"""
            row_index = evt.index[0]  # 获取行索引
            button_text = f"删除第 {row_index + 1} 行"
            return row_index, gr.update(value=button_text, visible=True)

        subtitle_editor.select(
            fn=on_select, inputs=[], outputs=[selected_row_state, delete_rows_btn]
        )

        # 切换批量替换弹窗显示状态
        def toggle_replace_modal(current_state):
            new_state = not current_state
            return gr.update(visible=new_state), new_state

        batch_replace_btn.click(
            fn=toggle_replace_modal,
            inputs=[replace_modal_state],
            outputs=[replace_modal, replace_modal_state],
        )

        # 隐藏批量替换弹窗
        def hide_replace_modal():
            return gr.update(visible=False), "", "", False

        cancel_replace_btn.click(
            fn=hide_replace_modal,
            inputs=[],
            outputs=[replace_modal, find_text, replace_text, replace_modal_state],
        )

        # 确认批量替换事件
        def confirm_replace_wrapper(df_data, find_text, replace_text):
            new_data, message = batch_replace_text(df_data, find_text, replace_text)
            return (
                new_data,
                message,
                gr.update(visible=True),
                find_text,
                replace_text,
                True,
            )

        confirm_replace_btn.click(
            fn=confirm_replace_wrapper,
            inputs=[subtitle_editor, find_text, replace_text],
            outputs=[
                subtitle_editor,
                status_message,
                replace_modal,
                find_text,
                replace_text,
                replace_modal_state,
            ],
        )

        # 删除选中行事件
        def delete_row_wrapper(df_data, selected_row_index):
            new_data, message = delete_selected_row(df_data, selected_row_index)
            return (
                new_data,
                message,
                None,
                gr.update(visible=False),
            )  # 清除选中状态并隐藏按钮

        delete_rows_btn.click(
            fn=delete_row_wrapper,
            inputs=[subtitle_editor, selected_row_state],
            outputs=[
                subtitle_editor,
                status_message,
                selected_row_state,
                delete_rows_btn,
            ],
        )

        # 切换高级设置显示状态
        def toggle_advanced_settings(current_state):
            new_state = not current_state
            button_text = "隐藏高级设置" if new_state else "高级设置"
            return gr.update(visible=new_state), new_state, gr.update(value=button_text)

        advanced_btn.click(
            fn=toggle_advanced_settings,
            inputs=[advanced_settings_state],
            outputs=[advanced_settings, advanced_settings_state, advanced_btn],
        )

        # 保存字幕事件（保存后自动刷新）
        save_subtitle_btn.click(
            fn=save_and_refresh_subtitle,
            inputs=[subtitle_editor],
            outputs=[status_message, subtitle_editor],
        )

        def init_interface():
            # 初始化时不加载字幕数据
            return []

        interface.load(fn=init_interface, inputs=[], outputs=[subtitle_editor])

    return interface


if __name__ == "__main__":
    interface = create_interface()
    interface.launch(share=False, server_name="127.0.0.1", server_port=7861, inbrowser=True)

