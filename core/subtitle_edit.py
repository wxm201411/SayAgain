import os
import json


def load_subtitle_data():
    """加载字幕数据并转换为DataFrame格式"""
    current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cache_dir = os.path.join(current_dir, "cache")
    subtitle_path = os.path.join(cache_dir, "subtitle.json")

    if not os.path.exists(subtitle_path):
        return []

    try:
        with open(subtitle_path, "r", encoding="utf-8") as f:
            subtitle_data = json.load(f)

        # 转换为DataFrame格式
        df_data = []
        for i, item in enumerate(subtitle_data, 1):
            df_data.append(
                [i, item.get("start", ""), item.get("end", ""), item.get("text", "")]
            )

        return df_data
    except Exception as e:
        print(f"加载字幕数据失败: {e}")
        return []


def save_subtitle_data(df_data):
    """保存字幕数据到JSON文件，智能处理序号为0的新增行"""
    # 添加详细的调试信息
    print("=" * 50)
    print("开始保存字幕数据")
    print(f"df_data 类型: {type(df_data)}")
    print("=" * 50)

    # 处理DataFrame或空数据的情况
    if df_data is None:
        print("df_data 为 None")
        return "没有字幕数据可保存"

    # 如果是DataFrame，检查是否为空
    if hasattr(df_data, "empty"):
        print("df_data 是 DataFrame 类型")
        if df_data.empty:
            print("DataFrame 为空")
            return "没有字幕数据可保存"
    # 如果是列表，检查长度
    elif isinstance(df_data, list) and len(df_data) == 0:
        print("df_data 是空列表")
        return "没有字幕数据可保存"

    current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cache_dir = os.path.join(current_dir, "cache")
    subtitle_path = os.path.join(cache_dir, "subtitle.json")

    try:
        # 先读取原始字幕数据，保持原有结构
        original_data = []
        if os.path.exists(subtitle_path):
            try:
                with open(subtitle_path, "r", encoding="utf-8") as f:
                    original_data = json.load(f)
                print(f"从 subtitle.json 读取原始数据，共 {len(original_data)} 条")
            except Exception as e:
                print(f"读取 subtitle.json 失败: {e}")
                original_data = []

        # 首先处理序号为0的新增行
        processed_df_data, processed_rows, updated_original_data = (
            process_new_subtitle_rows(df_data, original_data)
        )
        if processed_rows:
            print(f"已处理序号为0的新增行: {', '.join(processed_rows)}")

        # 将处理后的数据转换为列表格式
        if hasattr(processed_df_data, "values"):
            df_list = processed_df_data.values.tolist()
        elif isinstance(processed_df_data, list):
            df_list = processed_df_data
        else:
            df_list = []

        # 使用处理后的original_data作为最终数据
        subtitle_data = updated_original_data

        print(f"使用处理后的original_data，共 {len(subtitle_data)} 条")

        print(f"最终subtitle_data: 共 {len(subtitle_data)} 条")

        with open(subtitle_path, "w", encoding="utf-8") as f:
            json.dump(subtitle_data, f, ensure_ascii=False, indent=2)

        result_message = f"字幕已保存，共 {len(subtitle_data)} 条"
        if processed_rows:
            result_message += f"\n已智能处理新增行: {', '.join(processed_rows)}"

        print(f"字幕保存成功: {result_message}")
        return result_message

    except Exception as e:
        print(f"保存字幕异常: {e}")
        return f"保存字幕失败: {str(e)}"


def batch_replace_text(df_data, find_text, replace_text):
    """批量替换字幕文本"""
    # 检查DataFrame是否为空
    if df_data is None:
        return df_data, "没有字幕数据"

    # 如果是DataFrame，检查是否为空
    if hasattr(df_data, "empty"):
        if df_data.empty:
            return df_data, "没有字幕数据"
        # 将DataFrame转换为列表进行处理
        df_list = df_data.values.tolist()
    elif isinstance(df_data, list):
        if len(df_data) == 0:
            return df_data, "没有字幕数据"
        df_list = df_data
    else:
        return df_data, "数据格式错误"

    if not find_text:
        return df_data, "请输入要查找的文本"

    replaced_count = 0
    new_data = []

    for row in df_list:
        if len(row) >= 4:
            new_row = row.copy()
            if find_text in str(row[3]):
                new_row[3] = str(row[3]).replace(find_text, replace_text)
                replaced_count += 1
            new_data.append(new_row)
        else:
            new_data.append(row)

    message = f"已替换 {replaced_count} 处文本"
    return new_data, message


def delete_selected_row(df_data, selected_row_index):
    """删除选中的字幕行"""
    # 检查DataFrame是否为空
    if df_data is None:
        return df_data, "没有字幕数据"

    # 如果是DataFrame，检查是否为空
    if hasattr(df_data, "empty"):
        if df_data.empty:
            return df_data, "没有字幕数据"
        # 将DataFrame转换为列表进行处理
        df_list = df_data.values.tolist()
    elif isinstance(df_data, list):
        if len(df_data) == 0:
            return df_data, "没有字幕数据"
        df_list = df_data
    else:
        return df_data, "数据格式错误"

    if (
        selected_row_index is None
        or selected_row_index < 0
        or selected_row_index >= len(df_list)
    ):
        return df_data, "请先点击要删除的行"

    try:
        # 删除选中的行
        df_list.pop(selected_row_index)

        # 重新编号
        for i, row in enumerate(df_list):
            row[0] = i + 1

        return df_list, f"已删除第 {selected_row_index + 1} 行"

    except Exception as e:
        return df_data, f"删除失败: {str(e)}"


def split_word_data_by_text(text, original_word_data):
    """根据文本内容分割词级时间数据，返回匹配的词数据和剩余的词数据"""
    if not original_word_data or not text.strip():
        return [], original_word_data

    # 去除文本前后空格
    text = text.strip()

    # 累计字符数来匹配词级时间
    char_count = 0
    matched_words = []
    remaining_words = []
    text_matched = False

    for word_info in original_word_data:
        word_text = word_info[0]

        # 如果还在匹配目标文本
        if (
            not text_matched
            and char_count < len(text)
            and text[char_count : char_count + len(word_text)] == word_text
        ):
            matched_words.append(word_info)
            char_count += len(word_text)

            # 如果已经匹配完所有字符，标记为完成
            if char_count >= len(text):
                text_matched = True
        else:
            # 剩余的词数据
            remaining_words.append(word_info)

    return matched_words, remaining_words


def calculate_time_from_word_list(word_list):
    """从词列表计算开始和结束时间"""
    if not word_list:
        return None, None

    start_time = word_list[0][1]  # 第一个词的开始时间
    end_time = word_list[-1][2]  # 最后一个词的结束时间

    return start_time, end_time


def process_new_subtitle_rows(df_data, original_data):
    """处理序号为0的新增字幕行，自动计算时间并更新相关行"""
    # 检查df_data是否为空
    if df_data is None or not original_data:
        return df_data, [], original_data

    # 如果是DataFrame，检查是否为空
    if hasattr(df_data, "empty") and df_data.empty:
        return df_data, [], original_data

    # 如果是列表，检查长度
    if isinstance(df_data, list) and len(df_data) == 0:
        return df_data, [], original_data

    # 将DataFrame转换为列表进行处理
    if hasattr(df_data, "values"):
        df_list = df_data.values.tolist()
    elif isinstance(df_data, list):
        df_list = df_data
    else:
        return df_data, []

    processed_rows = []
    # 创建一个映射来存储新增行的完整数据结构
    new_row_data = {}

    # 找到所有序号为0的行
    zero_rows = []
    for i, row in enumerate(df_list):
        if len(row) >= 4 and (row[0] == 0 or str(row[0]) == "0"):
            zero_rows.append((i, row))

    if not zero_rows:
        return df_list, [], original_data

    print(f"发现 {len(zero_rows)} 个序号为0的新增行")

    # 处理每个序号为0的行
    for row_index, row in zero_rows:
        text = str(row[3]).strip()
        if not text:
            continue

        print(f"处理第 {row_index + 1} 行新增字幕: {text}")

        # 查找这个文本是从哪个原始行复制来的
        source_row_index = None
        source_item = None

        # 在原始数据中查找包含这个文本的行
        for orig_i, orig_item in enumerate(original_data):
            orig_text = orig_item.get("text", "")
            if text in orig_text:
                source_row_index = orig_i
                source_item = orig_item
                print(f"找到源行 {orig_i + 1}: {orig_text}")
                break

        if source_row_index is not None and source_item:
            source_word_data = source_item.get("word", [])

            if source_word_data:
                # 分割词级数据
                matched_words, remaining_words = split_word_data_by_text(
                    text, source_word_data
                )

                # 计算新行的时间
                new_start_time, new_end_time = calculate_time_from_word_list(
                    matched_words
                )

                if new_start_time is not None and new_end_time is not None:
                    # 更新新行的时间
                    row[1] = new_start_time
                    row[2] = new_end_time
                    print(f"新行时间: {new_start_time} - {new_end_time}")

                    # 创建新行的完整数据结构
                    new_item = source_item.copy()
                    new_item["text"] = text
                    new_item["start"] = new_start_time
                    new_item["end"] = new_end_time
                    new_item["word"] = matched_words
                    new_row_data[row_index] = new_item

                    # 更新源行的时间和词数据（移除已分割的部分）
                    orig_text = source_item.get("text", "")
                    remaining_text = orig_text.replace(text, "", 1).strip()

                    print(f"原始文本: '{orig_text}'")
                    print(f"要移除的文本: '{text}'")
                    print(f"剩余文本: '{remaining_text}'")
                    print(f"匹配的词数: {len(matched_words)}")
                    print(f"剩余的词数: {len(remaining_words)}")

                    if remaining_text and remaining_words:
                        # 计算剩余文本的时间
                        remaining_start, remaining_end = calculate_time_from_word_list(
                            remaining_words
                        )

                        # 直接更新原始数据中的源行
                        print(
                            f"更新源行 {source_row_index + 1}: '{orig_text}' -> '{remaining_text}'"
                        )
                        print(f"源行时间更新: {remaining_start} - {remaining_end}")
                        print(f"源行词级数据更新: {len(remaining_words)} 个词")

                        original_data[source_row_index]["text"] = remaining_text
                        original_data[source_row_index]["start"] = remaining_start
                        original_data[source_row_index]["end"] = remaining_end
                        original_data[source_row_index]["word"] = remaining_words
                    else:
                        # 如果没有剩余文本或词数据，说明整个源行都被分割了
                        print(f"源行 {source_row_index + 1} 的内容已完全分割，将被删除")
                        # 标记为删除（在后续处理中移除）
                        original_data[source_row_index] = None

                    processed_rows.append(f"第 {row_index + 1} 行")
                else:
                    print(f"无法计算第 {row_index + 1} 行的时间")
            else:
                print(f"源行 {source_row_index + 1} 没有词级数据")
        else:
            print(f"未找到第 {row_index + 1} 行的源数据")

    # 重新编号所有行
    for i, row in enumerate(df_list):
        row[0] = i + 1

    # 清理被标记为删除的项目（值为None的项目）
    original_data = [item for item in original_data if item is not None]
    print(f"清理后的original_data长度: {len(original_data)}")

    # 将新增行的完整数据结构添加到原始数据中
    # 按照row_index从小到大的顺序插入，但需要调整插入位置
    for row_index in sorted(new_row_data.keys()):
        new_item = new_row_data[row_index]
        # 插入位置需要根据当前original_data的长度来调整
        insert_position = min(row_index, len(original_data))
        original_data.insert(insert_position, new_item)
        print(f"在位置 {insert_position} 插入新行: {new_item['text']}")

    print(f"最终original_data内容:")
    for i, item in enumerate(original_data):
        if item:
            print(
                f"  第{i+1}行: '{item.get('text', '')}' ({item.get('start', 0)} - {item.get('end', 0)})"
            )

    return df_list, processed_rows, original_data


def save_and_refresh_subtitle(df_data):
    """保存字幕并刷新编辑器"""
    # 先保存字幕数据
    message = save_subtitle_data(df_data)
    # 重新加载字幕数据以显示更新后的结果
    refreshed_data = load_subtitle_data()
    return message, refreshed_data
