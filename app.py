import streamlit as st
import os
import chardet
import asyncio
import edge_tts
from mutagen.id3 import ID3, USLT, TIT2, TPE1, TALB, APIC
from mutagen.mp3 import MP3
import tempfile
import time
from datetime import datetime
import threading
import queue
import io
import xml.sax.saxutils as saxutils

# 设置页面配置
st.set_page_config(
    page_title="TXT转LRC与MP3生成器",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 初始化session state
if 'logs' not in st.session_state:
    st.session_state.logs = []
if 'processing' not in st.session_state:
    st.session_state.processing = False

def log_message(msg):
    timestamp = datetime.now().strftime("%H:%M:%S")
    st.session_state.logs.append(f"[{timestamp}] {msg}")
    # 强制刷新可以通过重新渲染实现，但在处理循环中可能需要占位符

def main():
    st.title("TXT转LRC与MP3生成器")
    st.markdown("将TXT文本转换为LRC歌词并生成语音MP3，支持分卷、编码选择与歌词内嵌。")

    with st.sidebar:
        st.header("设置")
        
        if st.button("🗑️ 清理所有生成文件"):
            clean_output_dir(output_dir)
            st.success("已清理输出目录")
            
        st.markdown("---")
        
        if st.button("📜 查看历史记录"):
            history = load_history()
            if history:
                st.write("**最近 50 条记录:**")
                for item in history:
                    icon = "✅" if item.get('status') == 'success' else "❌"
                    st.text(f"{icon} {item['timestamp']}\n{item['filename']}")
            else:
                st.info("暂无历史记录。")
                
        st.markdown("---")
        encoding_option = st.selectbox(
            "文本编码",
            ["Auto (自动检测)", "UTF-8", "GBK", "UTF-16"],
            index=0
        )
        
        # 语音设置
        voice = st.selectbox(
            "语音角色",
            [
                "zh-CN-XiaoxiaoNeural (女声)", 
                "zh-CN-YunxiNeural (男声)",
                "zh-CN-YunjianNeural (男声)",
                "zh-CN-XiaoyiNeural (女声)",
                "zh-CN-Liaoning-XiaobeiNeural (方言)",
                "en-US-JennyNeural (英语女声)",
                "en-US-GuyNeural (英语男声)"
            ]
        )
        voice_id = voice.split(" ")[0]
        
        rate = st.slider("语速", -50, 50, 0, format="%d%%")
        rate_str = f"{rate:+d}%"
        
        volume = st.slider("音量", -50, 50, 0, format="%d%%")
        volume_str = f"{volume:+d}%"

        # 分卷设置
        enable_split = st.checkbox("启用分卷功能", value=False)
        lines_per_file = 50
        if enable_split:
            lines_per_file = st.number_input("每卷行数", min_value=1, value=50)
        
        interval_ms = st.number_input("行间停顿 (毫秒)", min_value=0, max_value=5000, value=0, step=100)
        
        # 输出设置
        output_name_template = st.text_input("输出文件名模板", value="{filename}_{part}")
        st.caption("可用变量: {filename} (原文件名), {part} (卷号), {date} (日期)")
        
        embed_lyrics = st.checkbox("将LRC歌词封存入MP3 (ID3 Tag)", value=True)
        
    # 主界面
    
    # 历史记录侧边栏
    with st.sidebar:
        st.markdown("---")
        # 移除此处冗余的历史记录按钮，已移至上方
    
    uploaded_files = st.file_uploader("上传TXT文件", type=['txt'], accept_multiple_files=True)
    
    if uploaded_files:
        st.info(f"已选择 {len(uploaded_files)} 个文件")
        
        # 自动清理选项
        auto_clean = st.checkbox("开始前自动清空输出目录", value=True)
        
        # 初始化结果标志
        if 'results_ready' not in st.session_state:
            st.session_state.results_ready = False
        
        if st.button("开始处理", type="primary", disabled=st.session_state.processing):
            st.session_state.processing = True
            st.session_state.logs = []  # 清空日志
            st.session_state.results_ready = False # 重置结果
            
            # 创建进度条
            progress_bar = st.progress(0)
            status_text = st.empty()
            log_container = st.container()

            # 处理逻辑
            # 创建临时目录存放生成的文件
            output_dir = "output"
            if not os.path.exists(output_dir):
                os.makedirs(output_dir)
            
            try:
                # 运行异步任务
                asyncio.run(process_files(
                    uploaded_files, 
                    encoding_option, 
                    voice_id, 
                    rate_str, 
                    volume_str,
                    enable_split,
                    lines_per_file,
                    output_name_template,
                    embed_lyrics,
                    progress_bar,
                    status_text,
                    output_dir,
                    interval_ms,
                    auto_clean
                ))
                st.session_state.results_ready = True
                st.success("所有任务处理完成！请查看 output 目录。")
            except Exception as e:
                st.error(f"处理过程中发生错误: {e}")
            finally:
                st.session_state.processing = False
                st.rerun()
        
        # 显示下载按钮（打包下载或单独下载）
        if st.session_state.get('results_ready', False):
            output_dir = "output" # 确保 output_dir 可用
            if os.path.exists(output_dir):
                st.divider()
                st.subheader("生成文件列表")
                
                # 打包下载
                import zipfile
                zip_filename = "output.zip"
                zip_path = os.path.join(output_dir, zip_filename)
                
                # 仅当 zip 不存在时重新创建，或在处理完成后已经创建？
                # 这里我们在每次显示时检查，如果需要可以重新打包，但最好在 process_files 后打包一次
                # 为了简单，这里实时检查
                
                try:
                    with zipfile.ZipFile(zip_path, 'w') as zipf:
                        for root, dirs, files in os.walk(output_dir):
                            for file in files:
                                if file != zip_filename:
                                    zipf.write(os.path.join(root, file), file)
                    
                    if os.path.exists(zip_path):
                        with open(zip_path, "rb") as f:
                            st.download_button(
                                label="📦 打包下载所有文件 (ZIP)",
                                data=f,
                                file_name=zip_filename,
                                mime="application/zip"
                            )
                except Exception as e:
                    log_message(f"打包ZIP失败: {e}")

                generated_files = sorted([f for f in os.listdir(output_dir) if f != zip_filename])
                if generated_files:
                    for f in generated_files:
                        file_path = os.path.join(output_dir, f)
                        try:
                            with open(file_path, "rb") as file:
                                st.download_button(
                                    label=f"下载 {f}",
                                    data=file,
                                    file_name=f,
                                    mime="audio/mpeg" if f.endswith(".mp3") else "text/plain",
                                    key=f"btn_{f}" # 添加唯一 key 避免冲突
                                )
                        except Exception as e:
                            # 忽略无法读取的文件
                            pass

    # 日志显示区域
    st.divider()
    st.subheader("处理日志")
    log_area = st.empty()
    if st.session_state.logs:
        log_area.text_area("Log", "\n".join(st.session_state.logs), height=200)

import shutil
import json

def clean_output_dir(output_dir):
    """清理 output 目录中的旧文件"""
    if not os.path.exists(output_dir):
        return
    
    for filename in os.listdir(output_dir):
        file_path = os.path.join(output_dir, filename)
        try:
            if os.path.isfile(file_path) or os.path.islink(file_path):
                os.unlink(file_path)
            elif os.path.isdir(file_path):
                shutil.rmtree(file_path)
        except Exception as e:
            log_message(f"清理失败 {file_path}: {e}")
    log_message("已清理旧文件。")

def save_history(record):
    """保存生成记录"""
    history_file = "history.json"
    history = []
    if os.path.exists(history_file):
        try:
            with open(history_file, "r", encoding="utf-8") as f:
                history = json.load(f)
        except:
            pass
    
    # 添加新记录到开头
    history.insert(0, record)
    # 只保留最近 50 条
    history = history[:50]
    
    with open(history_file, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)

def load_history():
    """加载生成记录"""
    history_file = "history.json"
    if os.path.exists(history_file):
        try:
            with open(history_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            pass
    return []

async def process_files(files, encoding_opt, voice, rate, volume, split, split_lines, name_tmpl, embed, p_bar, status, output_dir, interval_ms, auto_clean=False):
    if auto_clean:
        clean_output_dir(output_dir)
        
    total_files = len(files)
    processed_count = 0
    
    for i, file in enumerate(files):
        status.text(f"正在读取: {file.name}")
        
        # 1. 读取文件内容
        content = ""
        try:
            raw_data = file.getvalue()
            encoding = "utf-8" # Default
            
            if encoding_opt.startswith("Auto"):
                detected = chardet.detect(raw_data)
                encoding = detected['encoding']
                if not encoding:
                    encoding = "utf-8" # Fallback
                log_message(f"文件 {file.name} 检测到编码: {encoding}")
            elif encoding_opt == "GBK":
                encoding = "gbk"
            elif encoding_opt == "UTF-16":
                encoding = "utf-16"
            
            try:
                content = raw_data.decode(encoding)
            except UnicodeDecodeError:
                # 尝试备选编码
                log_message(f"警告: {encoding} 解码失败，尝试 GBK...")
                try:
                    content = raw_data.decode("gbk")
                except:
                    log_message(f"错误: 无法解码文件 {file.name}")
                    continue
                    
        except Exception as e:
            log_message(f"错误: 读取文件 {file.name} 失败: {str(e)}")
            continue

        # 2. 分卷逻辑
        lines = [line.strip() for line in content.splitlines() if line.strip()]
        if not lines:
            log_message(f"警告: 文件 {file.name} 内容为空，跳过。")
            continue

        parts = []
        if split:
            for j in range(0, len(lines), split_lines):
                parts.append(lines[j:j + split_lines])
        else:
            parts.append(lines)

        # 3. 处理每个分卷
        total_parts = len(parts)
        base_filename = os.path.splitext(file.name)[0]
        
        for p_idx, part_lines in enumerate(parts):
            part_num = p_idx + 1
            # 格式化文件名
            # Windows 非法字符替换
            import re
            sanitized_base = re.sub(r'[\\/:*?"<>|]', '_', base_filename)
            
            out_name = name_tmpl.format(
                filename=sanitized_base,
                part=f"{part_num:03d}", 
                date=datetime.now().strftime("%Y%m%d")
            )
            
            # 再次确保输出文件名合法
            out_name = re.sub(r'[\\/:*?"<>|]', '_', out_name)
            
            status.text(f"正在生成: {out_name} (卷 {part_num}/{total_parts}) - {file.name}")
            
            # text_content = "\n".join(part_lines) # 不再需要合并文本
            
            mp3_path = os.path.join(output_dir, f"{out_name}.mp3")
            lrc_path = os.path.join(output_dir, f"{out_name}.lrc")
            
            try:
                await generate_audio_and_lrc(
                    part_lines, 
                    mp3_path,
                    lrc_path,
                    voice, 
                    rate, 
                    volume, 
                    embed,
                    interval_ms
                )
                log_message(f"成功: {out_name}.mp3 和 .lrc")
                
                # 记录历史
                save_history({
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "filename": out_name,
                    "voice": voice,
                    "status": "success"
                })
                
            except Exception as e:
                log_message(f"失败: 生成 {out_name} 出错: {str(e)}")
                save_history({
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "filename": out_name,
                    "voice": voice,
                    "status": "failed",
                    "error": str(e)
                })
            
            # 更新总进度 (这里只是简单估算)
            processed_count += 1
            # p_bar.progress(...) # 需要更复杂的进度计算，这里简化
            
    p_bar.progress(1.0)
    status.text("所有处理完成")

async def generate_single_line(line, voice, rate, volume, interval_ms, semaphore):
    async with semaphore:
        try:
            # 构造 SSML
            escaped_text = saxutils.escape(line)
            # 添加停顿
            ssml_text = escaped_text
            if interval_ms > 0:
                ssml_text += f'<break time="{interval_ms}ms"/>'
            
            full_ssml = (
                f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">'
                f'<voice name="{voice}">'
                f'<prosody rate="{rate}" volume="{volume}">'
                f'{ssml_text}'
                f'</prosody>'
                f'</voice>'
                f'</speak>'
            )
            
            communicate = edge_tts.Communicate(full_ssml, voice)
            
            # 暂存音频数据以计算时长
            temp_audio = io.BytesIO()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    temp_audio.write(chunk["data"])
            
            # 获取时长
            duration_ms = 0
            temp_audio.seek(0)
            try:
                mp3_info = MP3(fileobj=temp_audio).info
                duration_ms = mp3_info.length * 1000
            except Exception as e:
                # 可能是生成失败或太短
                print(f"Error getting duration for line '{line}': {e}")
                pass
            
            return {
                "audio_data": temp_audio.getvalue(),
                "duration_ms": duration_ms,
                "text": line
            }
        except Exception as e:
            print(f"Error processing line '{line}': {e}")
            return None

async def generate_audio_and_lrc(lines, mp3_path, lrc_path, voice, rate, volume, embed, interval_ms):
    current_time_ms = 0
    lrc_entries = []
    
    # 并发控制
    semaphore = asyncio.Semaphore(10) # 限制并发数为 10
    
    # 预处理行，去除空行
    valid_lines = [line.strip() for line in lines if line.strip()]
    
    tasks = []
    for line in valid_lines:
        task = generate_single_line(line, voice, rate, volume, interval_ms, semaphore)
        tasks.append(task)
        
    # 并发执行
    results = await asyncio.gather(*tasks)
    
    with open(mp3_path, "wb") as final_mp3:
        for result in results:
            if not result:
                continue
            
            # 解包结果
            # 注意：results 的顺序与 tasks 顺序一致，即与 valid_lines 顺序一致
            line = result["text"]
            duration_ms = result["duration_ms"]
            audio_data = result["audio_data"]
            
            # 写入最终文件
            final_mp3.write(audio_data)
            
            # 记录 LRC
            # 格式 [mm:ss.xx]
            minutes = int(current_time_ms // 60000)
            seconds = int((current_time_ms % 60000) // 1000)
            milliseconds = int((current_time_ms % 1000) // 10) # 两位毫秒
            time_tag = f"[{minutes:02d}:{seconds:02d}.{milliseconds:02d}]"
            lrc_entries.append(f"{time_tag}{line}")
            
            current_time_ms += duration_ms

    # 写入 LRC 文件
    lrc_content = "\n".join(lrc_entries)
    with open(lrc_path, "w", encoding="utf-8") as f:
        f.write(lrc_content)
        
    # 3. 嵌入歌词到 MP3
    if embed:
        try:
            # 需要重新读取文件以确保mutagen能处理
            audio = MP3(mp3_path, ID3=ID3)
            try:
                audio.add_tags()
            except:
                pass
            
            # 添加歌词
            audio.tags.add(USLT(encoding=3, lang='eng', desc='Lyrics', text=lrc_content))
            # 添加标题 (文件名)
            title = os.path.splitext(os.path.basename(mp3_path))[0]
            audio.tags.add(TIT2(encoding=3, text=title))
            audio.tags.add(TPE1(encoding=3, text=voice)) # 艺术家设为语音名
            
            audio.save()
        except Exception as e:
            log_message(f"警告: 无法写入ID3标签到 {mp3_path}: {e}")

def srt_to_lrc(srt_content):
    lines = srt_content.splitlines()
    lrc_lines = []
    
    # 简单正则匹配 SRT 时间戳
    import re
    # SRT time: 00:00:05,100 --> 00:00:10,200 (注意是逗号)
    time_pattern = re.compile(r"(\d{2}):(\d{2}):(\d{2}),(\d{3}) --> .*")
    
    current_time_tag = ""
    
    for line in lines:
        if "-->" in line:
            match = time_pattern.match(line.strip())
            if match:
                h, m, s, ms = match.groups()
                total_min = int(h) * 60 + int(m)
                # LRC标准: [mm:ss.xx]
                lrc_time = f"[{total_min:02d}:{s}.{int(ms)//10:02d}]"
                current_time_tag = lrc_time
        elif line.strip() and not line.strip().isdigit():
            if current_time_tag:
                lrc_lines.append(f"{current_time_tag}{line.strip()}")
                current_time_tag = "" 
                
    return "\n".join(lrc_lines)


if __name__ == "__main__":
    main()
