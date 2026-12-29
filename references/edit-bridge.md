# 一个字消失以后 · 把样片交成能继续剪的工程

想让观众感到孤独，试着把最后一次动作和最后一次看清分开。沙上的“心”已经被浪冲掉，眼睛还会回到那块沙上找一遍。雨夜的电话已经看清，观众还在等谁把它拿起来。下面两条短片用不同的方法把这段等待留出来。

![沙上写心与雨夜空亭的关键画面和分轨波形](edit-bridge.jpg)

## 一、先试改一个地方

独立练习包解压到可写目录，保留 sand-edit 和 rain-edit 各自的 media 子目录。直接看各自的 preview/final.mp4。只剪辑就打开 edit.blend，建议用 Blender 5.3.1 或兼容版本，先复制整个工程文件夹。播放器停在首帧时可把鼠标放到序列编辑区，按 Home 查看全段。若中文标记挤在一起，放大前两秒，按下表跳帧。没有安装 Blender 时，可参照第六节尝试 XML。

- **先听海浪**。打开 sand-edit。最上方第 3 通道是无声视频。第 1 通道 A01 是连续海浪，第 2 通道 A02 是四笔划沙。只静音 A02，回到 B1，边看边听到 B97。恢复后重播。让一个没看过的人说说，他从哪一刻意识到沙上写的是字。若听成铅笔划纸，先把 A02 的 Volume 由 1 调到 0.71，再比较，不要同时调海浪。
- **再试留白**。保持原工程 288 帧，在副本里分别预览到 B204 和 B288。前者给一眼空沙，后者再留 84 帧，约 3.50 秒。看停在前者时，观众是否仍觉得字在水下。若要正式缩短版本，先给海浪另做淡出，更新剪辑表、标记与分轨长度，再按新长度出片。只改播放范围适合比较。
- **再换个空间**。打开 rain-edit。锁住第 4 通道 V1，先关掉第 2 通道的玻璃雨和第 3 通道的街声。听底雨从暖灯一直走到空亭，再分两次恢复另外两轨。切镜变顺的地方应当是声场先变、画面后变。若想验证这一点，可在副本里把玻璃轨向右挪 12 帧再听一次，最后撤销。该轨开头已含静音，保持原位才是原定的提前量。
- **避免叠音**。media/v01.mp4 已剥离内嵌声，全部 WAV 都从 B1 起。reference.wav 是编码前的参考混音，只作对照。不要让参考混音和分轨同时发声。视频里没有歌曲。用户指定保持原音时，另按[母带检查](finishing.md)核对原始声音，不要把这里的 AAC 重编码流程用于原音直拷。

## 二、沙滩版 · 让观众先看到空白，再知道它意味着什么

[沙滩时间表](sand-edit.json)只含一个镜头，12 个标记。N 从零计，Blender 用 B=N+1。时间为 N×1001/24000 秒。画面上的浪一直动，标记只用来定位，不会把镜头切断。

| N | B | 画面与声音 | 改动时检查 |
|---|---|---|---|
| 0、5 | 1、6 | 先是空沙，见到第一道短痕才有细小摩擦 | 从第一帧就听到划沙，检查 A02 是否被裁掉前导静音。 |
| 12、29、36 | 13、30、37 | 卧钩转弯，再落两个点 | 逐帧走过 N11、28、35，提笔处划沙轨应静音，海浪继续。 |
| 42 | 43 | 完整字出现，至 N66 共保留 25 帧 | 约 1.043 秒可读。别把字的亮度提到比浪花更显眼。 |
| 67、96 | 68、97 | 第一处接触，再到原笔画约一半消失 | 从画面上方不规则地擦下去。把其他位置的字槽放大，未触水处不应一起变淡。 |
| 123、143 | 124、144 | 原笔画归零，随后沟沿和亮沙也清掉 | 这时水还压着画面。在这两处直接切黑，观众很难确认字是不是真的没了。 |
| 203、248 | 204、249 | 视线回到原来的落字点 | 把这两帧与 N42 并排。找同一块沙，别让新字幕或第二个动作占了它。最后一帧 B288 仍有海水运动。 |

**改字形或运镜**。V1 已经合成好字槽与浪线。独立练习包另给 sand-edit/ink/ink.blend 与 43 张 EXR。打开笔迹工程选 Ink 1.1 调卧钩，Ink 1.2、1.3 调末两点。这个工程只生成笔迹，编辑后不会自动刷新 V1。另存到空目录，设 B1–43，保持透明背景与 EXR 输出，路径 //ink_####.exr。按[逐笔合成第四、五节](trace.md)取得匹配的实拍底片，重算增益、冲刷和拟音，再把新画面和两条 WAV 一起重新建工程。改变字框位置后要重新检查浪线是否覆盖全部笔画。移动机位按[沙面跟踪](shore-push.md)做，保证沟沿跟着地面移动。

## 三、雨夜版 · 用耳朵先把人带到下一镜

[剪辑表](booth-edit.json)中的 start、end 对应时间线，in、out 对应各自源文件，区间都含左不含右。以下源帧只用于原片版。成片版的源位置等于时间线位置。

| 画面 | 时间线 N | Blender 可见帧 | 原片 F | 可用前 / 后余量 |
|---|---|---|---|---|
| 雨窗暖灯 | [0,72) | 1–72 | 99839 [242,314) | 242 / 166 帧 |
| 玻璃到按键 | [72,180) | 73–180 | 100868 [24,132) | 24 / 43 帧 |
| 无人接听 | [180,288) | 181–288 | 100869 [127,235) | 127 / 8 帧 |

1. **先放声**。N0 有底雨。N60 玻璃声渐入，N72 硬切电话。N168 街声开始抬起，N180 切亭外。两组声音均提前 12 帧，等于 24024 个采样点，约 0.5005 秒。N261 开始淡出。把新镜的声音提前是 J-cut 的一种用法，边界处音量很小，首个可听雨点会稍后出现。
2. **再看焦点**。N99 前景开始明显变软，N123 玻璃已经虚掉，按键还没清楚。保留到 N144 后，再等 36 帧才切远。逐帧看 N179、180，按键的空间位置能否把眼睛带到亭内。素材与测量方法见[雨夜移焦](rain-booth.md)。
3. **试调切口**。只在原片版练习。要把第二刀延后六帧且维持总长，第二镜 stop 和 source_out 改为 186、138，第三镜 first 和 source_in 改为 186、133，同时将 cuts 第二项与切镜标记改成 186。若沿用原 WAV，街声就提前了 18 帧。想保持 12 帧，需将街声的渐入边界重做在 N174，再更新标记。单独拖动标记不会移动声音。
4. **识别余量**。随包成片版的三段共用同一条已调色的画面。向外拉长第二镜会露出原来剪进去的空亭。想要真正多看几帧按键，按第五节重建原片版。原片版保留源片颜色，成片的冷暖处理需按原教程另做。

## 四、理解文件与可交换的范围

| 文件 | 修改与交接 |
|---|---|
| edit.blend | Blender VSE 编辑工程。画面与声音使用 //media 相对路径。移动时一起复制，避免两个练习中同名的 v01.mp4 串片。 |
| edit.json | 建工程时的帧表快照。用来核对长度、路径、切口与标记。对 Blender 的手工修改不会同步到它。 |
| edit.xml | FCP 7 的 xmeml v5。交换直切、片段、音频和标记。它引用建表时的绝对路径，重链会从 JSON 重新生成，无法把后来手剪的 Blender 改动导回去。 |
| media | 每个 v 文件只留第一路视频，每个 a 文件为一条完整双声道效果轨。A01、A02 名称与文件号对应。 |
| preview | final.mp4 为 Blender 重渲预览，exact.wav 为配套 PCM。timing.json 记录尾差，audio/mix.json 和 review 记录声音与画面质检，otio.json 记录 XML 回读，frames.json 为抽帧比对。 |

**适用边界**。脚本针对零起点、逐行、方形像素、等尺寸、同帧率的短片直切。输入应为可无损重新封装进 MP4 的视频，建议 H.264。检测 8 位 yuv420p、电视范围、BT.709 三项色彩标记、无旋转及逐帧显示时间。自行核对方形像素和逐行扫描。支持 24、25、30、50、60 以及 24000/1001、30000/1001、60000/1001。XML 按相应整数 timebase 与 ntsc 写出，时间码从零起，按 NDF。原机时间码、多机位、嵌套、变速、转场、Fusion 节点和调色树都不在本模板的交换范围内。标记与立体声解释还取决于接收软件。

## 五、从自己的素材重建

下方 PowerShell 在双工程练习包解压后的根目录执行。只打开工程不用安装 Python。重建需要 Python 3.11 以上、NumPy、带 AAC 的 FFmpeg 和 ffprobe。画面检查另需 OpenCV。Blender 脚本用独立后台进程，实测为 bpy 5.3.1。不要在正编辑的 Blender 窗口里执行建工程脚本，它会加载出厂视频编辑模板。所有输出目录或新 XML 文件名均须未占用。

~~~powershell
$s = '.\lyric-cinema\scripts'
$p = '.\lyric-cinema\references'
$plan = "$p\sand-edit.json"
$d = '.\sand-edit'
python -B "$s\edit_bridge.py" build $plan .\new-sand --master "$d\media\v01.mp4" --stems "$d\media\a01.wav" "$d\media\a02.wav"
blender -b --factory-startup --python-exit-code 1 -P "$s\bridge_vse.py" -- .\new-sand
~~~

[建表脚本](../scripts/edit_bridge.py)用输入 WAV 的文件名作音轨标签。上面用随包编号文件重建，轨道会显示 a01、a02。想显示 sea、sand，可用原本命名的文件建表。视频首轨无重编码复制，源音频全部剥离。每个 WAV 要从 N0 开始，48 kHz 双声道 PCM16，采样数应为 round(总帧数×48000/帧率)，建表容许一个采样的取整差。不要把短音效当成完整分轨。

要用有余量的素材，先按[原片表](rain-booth.md)核对三个视频的版本、顺序、帧数和许可。下面路径换成本机的匹配文件。新片先写自己的计划，保留整数帧、严格递增的 cuts 和每段 shots。必须满足 source_out−source_in=stop−first，最后一段 stop=frames，且相邻段首尾吻合。

~~~powershell
$m = '.\rain-edit\media'
python -B "$s\edit_bridge.py" build "$p\booth-edit.json" .\raw-rain --sources D:\media\99839.mp4 D:\media\100868.mp4 D:\media\100869.mp4 --stems "$m\a01.wav" "$m\a02.wav" "$m\a03.wav"
blender -b --factory-startup --python-exit-code 1 -P "$s\bridge_vse.py" -- .\raw-rain
~~~

[生成 Blender 工程](../scripts/bridge_vse.py)时，视频素材的内容起点为 1+start−in。第一镜为 −241，左侧手柄截到 B1，右侧到 B73，实际最后可见 B72。第三镜右手柄 B289，渲染最后一帧 B288。若第一镜误从 F0 起放，先检查内容起点和左手柄，不要在片头补 242 帧黑场。

## 六、送往 Resolve 与独立回读

先切到练习包根目录，设置上一节的 $s。移动过的文件夹或新解压的 ZIP 要先重链，即使旧目录仍在。否则导入时可能无提示地用到旧工作区的媒体。

~~~powershell
$d = '.\sand-edit'
python -B "$s\edit_bridge.py" relink $d "$d\local.xml"
python -B "$s\check_bridge.py" $d --xml "$d\local.xml" --report "$d\local-check.json"
~~~

第二行 Python 检查为可选步骤，需在同一 Python 环境安装 OpenTimelineIO 和 otio-fcp-adapter，本轮用 0.18.1 与 1.0.0。[检查器](../scripts/check_bridge.py)读取 FCP XML，逐项与 edit.json 核对。立体声声像、响度和画面解码另验。换雨夜版只改 $d。若手工编辑了 XML，请留存原件，检查器会报告与建表快照不一致的地方。

1. 在空工程先设置 1280×720、23.976 时间线，导入时间线时选择 local.xml。若显示离线，先查导入的文件是不是刚刚重链的版本，再指向本练习自己的 media。
2. 确认沙滩版 1 个画面片段、2 个声音片段、12 个标记，雨夜版 3 个画面片段、3 个声音片段、9 个标记。接收端若未保留标记，就对着 edit.json 的 frame 和 name 重建。若时间码从 01:00:00:00 显示，先扣除时间线起点再查相对帧。
3. 在素材属性中确认每个 WAV 的左右声道都被解释为一个立体声对。单独听每轨，左右电平都应响应。若只剩左声道或出现双份声音，可只保留 XML 画面，手工把原 WAV 各放一个立体声轨，从首帧统一起放。
4. 抽查沙滩 N42、96、143、248，或雨夜 N71→72、N179→180。对比参考混音和预览，导出后再查。**本机没有 Resolve**，上述是导入与验收步骤。实测只覆盖 Blender 后台与 OpenTimelineIO 的 XML 解析。

## 七、从 Blender 输出并检查最后一帧

在练习包根目录运行。保持示例尺寸、速率、总长，先保存 edit.blend。要保留当前版本，先复制文件夹再保存。使用 bpy 独立环境时可把下方 Blender 命令替换为 python -B "$s\vse_render.py" $d .\render-test。

~~~powershell
$s = '.\lyric-cinema\scripts'
$d = '.\sand-edit'
$plan = '.\lyric-cinema\references\sand-edit.json'
blender -b --factory-startup --python-exit-code 1 -P "$s\vse_render.py" -- $d .\render-test
python -B "$s\vse_finish.py" $d .\render-test .\deliver-test
python -B "$s\review.py" .\deliver-test\final.mp4 .\picture-test --timeline $plan --scan --frames 0 5 42 66 67 96 123 143 203 248 287
python -B "$s\check_mix.py" .\deliver-test\final.mp4 $plan .\audio-test --reference "$d\reference.wav"
~~~

换雨夜版时用 rain-edit 和 booth-edit.json，另查 60、71、72、99、123、144、168、179、180、261。若主动改过混音，最后一步改用新生成的 deliver-test\exact.wav 作编码前参考。旧 reference.wav 保留用于盲听。

- [渲染脚本](../scripts/vse_render.py)单独输出无声 picture.mp4 和 48 kHz PCM16 的 mix.wav。直接用 Blender 输出带 AAC 的雨夜测试片时，画面 12.012 秒，音频 12.032 秒。另导 WAV 时，accuracy=128 在本机给了 576640 个采样帧，末 64 个双声道采样帧全为零。两类尾差是不同阶段的现象。
- [齐尾脚本](../scripts/vse_finish.py)先检查帧数和实际展示时间。两片每帧 2002 个采样点，288 帧应有 576576 个。只在多出 0–4096 个且超出部分每个字节为零时截取。短文件、异常长文件、尾部有声或损坏都停止。不要把 64 写成固定裁切量。重新封装时复制视频，只编码混音，最终检查 MP4 两流的起点和时长。AAC 解码器可能返回填充样本，要做样本级拼接时用 exact.wav。
- 两份交付预览均从工程重渲，成片相对 V1 已经经历一次 Blender 编码。**只有齐尾这一步**经解码视频 SHA-256 核对无画面变化。288 帧未命中整帧近黑或相邻画面完全相同。音视频均为 12.012 秒，沙滩版 −20.5 LUFS、−7.5 dBTP，雨夜版 −20.3 LUFS、−6.0 dBTP。对照原混音的 5 个和 6 个窗口均测得 0 ms 偏移，PCM 最大差 1 个 16 位码值。这是本机结果，不是发布平台响度规范。
- 错帧复查对每份工程抽取 11 帧 Blender PNG，与预期源帧、可用的前后各一帧比 RGB 平均绝对差。含原片版在内的三套工程共 33 次，最低误差均落在预期帧。低运动画面遇到结果冲突时，用 FFmpeg 的 scale 设 in_color_matrix=bt709、in_range=tv、out_range=pc、flags=accurate_rnd+full_chroma_int+bilinear，再用亮度平面复核。雨夜原片版 N144 的正确来源是第二条 F96，直接用默认 RGB 转换曾误选 F97。相邻帧几乎不动时也要查看剪辑表，不能只信误差排名。

## 八、来源与复查范围

2026-12-27 查阅 [Apple XMEML 元素](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Elements/Elements.html)与[格式主题](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Topics/Topics.html)，用于核对 pathurl、rate、轨道与时间字段。这里的 FCP 7 XML 与现代 Final Cut Pro 的 FCPXML 格式不同。[OpenTimelineIO 适配器](https://github.com/OpenTimelineIO/otio-fcp-adapter)用于独立解析。[Blackmagic Design 剪辑页](https://www.blackmagicdesign.com/products/davinciresolve/edit)可继续查剪辑功能。实拍来源为 [Mixkit](https://mixkit.co/license/)，单条链接与取用区间见[沙滩](trace.md)和[雨夜](rain-booth.md)。练习包不分发未剪辑的第三方原片。再次使用前按对应条目的当时许可和使用场景核实。
