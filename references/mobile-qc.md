# 移动端封面与压缩验收

![封面与低码率代理的对照](mobile-board.jpg)

想用手机截图估计按钮和底部文案会不会挡住字，或从无字参考帧量字沟对比度，见[双字长屏验收](we-mobile.md)第四、五节。

手机交付至少有三张画面需要单独看。封面首帧、第一处关键字画面、最后一个空镜。横版和竖版通过后，小屏压缩仍可能把细笔、沙粒和暗部合成一块。这里用本地低码率代理做压力测试，不声称它等同于抖音或其他平台的实际转码。

## 一、先定封面，再看压缩

封面首帧应能说明这条片子是什么。沙滩字已经在第一帧出现，所以本练习选 N0。不要用海水完全盖住字的中段做封面，也不要在封面另加一行“孤独”解释画面。若歌曲需要更强的点击信息，可以另做一张设计封面，但不要把设计封面重新写回视频第一帧。

竖版封面继承清晰带的位置。重要的字、脸、手和 Logo 距左右边界各至少 48 px，顶部约 160 px、底部约 220 px 只放环境或装饰。抖音界面和设备会变化，数字是本项目的保守检查值，不是平台保证的固定 UI 边界。

## 二、本地压力测试做什么

scripts/mobile_qc.py 接受本 Skill 生成的 720×1280、24000/1001、BT.709 电视范围母版。先生成以下前三项。第四项由验收命令另外生成。

- mobile-pressure.mp4 是 540×960、H.264、CRF 28、最高约 1200 kbps、AAC 96 kbps 的本地压力代理。
- cover.jpg 是视频第 0 帧的 720×1280 封面图。
- mobile-qc.json 记录母版、代理尺寸、码率和安全区。文件中明确标记这不是平台实际转码结果。
- picture-qc 与 audio-qc 由现有 review.py 和 check_mix.py 生成。

代理会先暴露这些问题。笔画末端在手机尺寸消失，暗沙出现一整片色块，浪边的细泡沫闪烁，字幕落进界面区域，切点两侧色温变化被压缩放大。看到问题时回到母版改构图、笔宽、局部对比度或字幕位置，再重新导出代理。不要用锐化和过饱和掩盖编码损失。

## 三、复现命令

解压 mobile-qc.zip，进入含 scripts、timeline.json、vertical-delivery.mp4 和 coast.wav 的目录。sample 子目录存放已做好的代理和检查记录。以下命令另写到 trial 目录，请使用尚不存在的新目录名。Python 3.11 以上，安装 OpenCV、NumPy，确保 PATH 能找到提供 libx264、AAC、ebur128 的 ffmpeg 和 ffprobe。仅运行 Skill 时，需准备同规格的成片、对应的 PCM 参考和时间表。

~~~powershell
python -B scripts/mobile_qc.py vertical-delivery.mp4 trial
$plan = Get-Content timeline.json -Raw | ConvertFrom-Json
$plan.width = 540
$plan.height = 960
$plan | ConvertTo-Json -Depth 8 | Set-Content trial/timeline.json -Encoding utf8
python -B scripts/review.py trial/mobile-pressure.mp4 trial/picture-qc --timeline trial/timeline.json --frames 0 96 123 263 264 265 431 --scan
python -B scripts/check_mix.py trial/mobile-pressure.mp4 trial/timeline.json trial/audio-qc --reference coast.wav
~~~

mobile_qc.py 会拒绝已经存在的目录和不符合规格的母版。低码率代理重新编码音频，不能用 --source-audio 要求 AAC 字节完全相同。用同一段 PCM 参考做波形相关检查，确认压缩没有挪动音频起点。

## 四、验收表

| 检查点 | 通过条件 | 发现问题后的动作 |
|---|---|---|
| 封面 N0 | 一眼能认出沙字，左右没有被界面按钮占用 | 改封面帧或保留更完整的沙面，不在画面上加解释性文案 |
| N96 | 卧钩仍可读，水线和字槽没有糊成相同亮度 | 增加字槽对比或减弱虚化背景，避免细线小于手机显示的 2 px |
| N263 / N264 | 硬切两侧都没有黑帧、跳色或字重新出现 | 重新对齐切点，保持切点两侧色彩管理和 Alpha 分支一致 |
| N431 | 远海尾帧没有残字，亮带保留层次，暗部不被压成块 | 先减局部对比度，再考虑提高整体码率 |
| 字幕安全区 | 重要信息不靠近上下 160/220 px 边缘，左右各留 48 px | 移动字幕层，重新生成竖版和代理 |

## 五、不要过度解读代理

不同平台会使用不同的分辨率、码率、锐化、色彩转换和音频编码。代理只回答“这套构图在较差条件下是否仍然可读”。它不能证明上传后一定保持相同清晰度，也不能替代目标手机实看。上传前保留母版、竖版交付、封面和平台返回文件，平台返回文件只做观察，不覆盖本地交付物。

本轮实测输入为 720×1280、432 帧。代理全段抽查与近黑、重复帧扫描通过，六个声音窗口与 PCM 参考的相关峰均为 0 ms。抖音上传页面和真实平台转码未在本机实测。
