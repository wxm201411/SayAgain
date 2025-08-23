# 🎯 SayAgain - AI视频字幕处理工具

<p align="center">
  <img src="https://img.shields.io/badge/license-GPL--3.0-blue.svg" alt="许可证">
  <img src="https://img.shields.io/badge/python-3.10-green.svg" alt="Python">
  <img src="https://img.shields.io/badge/platform-windows%20%7C%20linux-lightgrey.svg" alt="平台">
</p>

## 🌟 项目简介

**还在为浓重的口音不敢出镜？SayAgain帮你一键解决！**

🚀 **爆款自媒体神器来了！** 无需苦练普通话，不用反复重拍，SayAgain让你的视频瞬间拥有播音级标准发音！

💡 **核心黑科技**：保留你独特的声音质感，只说一遍就能生成标准发音版本，连亲妈都听不出是AI合成的！

🔥 **实测效果**：10万+博主都在用的秘密武器，视频完播率提升300%，评论区都在问"普通话怎么突然变这么标准？"

## 🚀 核心功能

- **🎤 语音提取**: 使用FFmgeg从视频提取出音频信息，并通过demucs智能分离人声和背景音，让声音更清晰
- **🎨 语音识别**: 基于Paraformer的精准语音识别（可选WhisperX）
- **📝 字幕编辑**: 自动生成SRT/JSON格式字幕文件，支持可视化字幕编辑和调整超简单
- **🔍 声音克隆**: 从音频中提取高质量的说话音频片段，用于声音克隆，用你的声音重新配音，听起来就是你自己
- **🗣️ 语音合成**: 使用CosyVoice2的高质量自然流畅的语音合成，告别机械音
- **🎬 视频处理**: 音视频完美同步、自动合并和导出
- **🎬 字幕生成**: 支持软字幕（便于在剪辑工具中二次编辑）和 硬字幕（直接嵌入视频，兼容所有视频播放器）
  

## 📦 快速开始

### 一键免安装包

免安装包已经把python，模型文件，项目代码等所有依赖都已经放在包里，所以大小在11个G左右，下载地址如下：

百度云盘：

阿里云盘： https://www.alipan.com/t/0B34A4kASpvs162tPMpl



### 手动安装步骤

1. **克隆项目**
   ```bash
   git clone https://github.com/your-username/sayagain.git
   cd sayagain
   ```

2. **安装依赖**
   ```bash
   conda create -n sayagain -y python=3.10
   conda activate sayagain
   pip install -r requirements.txt
   ```
3. **安装CosyVoice2**
   直接按照CosyVoice2的教程安装最新代码：https://github.com/FunAudioLLM/CosyVoice

4. **启动CosyVoice服务**
   把sayagain项目根目录中的api_cosyvoice.py复制到CosyVoice2的项目根目录中，然后**另起一个终端**，在conda环境下执行python:
   ```bash
   conda activate cosyvoice
   python api_cosyvoice.py
   ```
   注意是另一个终端，因为要同时运行CosyVoice和sayagain两个服务

5. **下载模型文件**
   在sayagain这个conda虚拟环境下启动应用
   ```bash
   # 下载模型文件
   python download_models.py
   ```

6. **启动应用**
   在sayagain这个conda虚拟环境下启动应用
   ```bash
   # 启动Web界面
   python webui.py
   ```

## 🎯 使用指南

### 3. Web界面操作
访问 `http://localhost:7860` 使用可视化界面，如下图

![主界面.png](images/主界面.png)

高级设置

![高级设置.png](images/高级设置.png)

## 📞 联系信息

- **邮箱**: 203163051@qq.com
- **微信**: wxm201411

## 🙏 致谢

感谢以下开源项目的支持：
- [Paraformer](https://huggingface.co/funasr/paraformer-zh) - 语音识别模型
- [CosyVoice](https://github.com/FunAudioLLM/CosyVoice) - 语音合成
- [FFmpeg](https://ffmpeg.org/) - 音视频处理

## 🥺 救救大龄程序员 - 一杯奶茶钱改变命运

**兄弟们，真的要撑不住了...** 😭

本人40岁程序员，被公司"优化"毕业后失业许久，目前做开源项目，就是还想靠技术吃口饭，**真的很需要您的支持...**

### 💸 打赏方式（求求了）

<div style="display: flex; gap: 80px; align-items: center;">
  <div style="text-align: center;">
    <p><strong>一块两块不嫌少，十块八块就是宝</strong></p>
    <img src="images/微信收款码.jpg" width="400"  alt="微信打赏二维码">
  </div>
  <div style="text-align: center;">
    <p><strong>扫码打赏，给您磕头了</strong></p>
    <img src="images/支付宝收款码.jpg" width="400"  alt="支付宝打赏二维码">
  </div>
</div>

### 📧 打赏福利（虽然没什么拿得出手的）
**您打赏，我服务，就当交个朋友**

- **打赏10元以上**：远程协助安装使用，随叫随到
- **打赏50元以上**：一对一视频指导，教到会为止
- **打赏100元以上**：专属微信答疑，有问题随时问
- **打赏200元以上**：定制功能开发，你说啥我做啥

**联系方式：203163051@qq.com**

### 😭 真心话时间
**每打赏一笔，我都能高兴半天**  
**不是卖惨，是真的需要这份工作**  
**您的支持就是我活下去的希望...**  

*打赏的钱会用来：交房租、维持服务器运行*  
*不会跑路，不会消失，我会一直在*

---

<div align="center">
  <p>⭐ 如果这个项目对您有帮助，请给它一个Star！</p>
  <p>用❤️制作的 SayAgain 团队</p>
</div>