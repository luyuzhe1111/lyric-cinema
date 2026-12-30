# 从选段到达芬奇成片

车流片交接时按[镜头表](night.json)列出源帧、步长、窗口、保护区，另给出原速依据。用[离线对照](../scripts/night_lab.py)判断车灯是否破坏遮挡，再用[渲染脚本](../scripts/night.py)设清空点。检查 frames.csv 中新镜头首次输出的 F_first 没有早于剪口。全片切点与局部 F 的换算、声音先入后出见[借一盏红灯](night.md)。

手作片交接时用[八镜表](clay.json)记下器物和动作，保留接触位置、工具退出与结果露出三种标记。先用[四轨练习](../scripts/clay_lab.py)听轮声提前进和延后退，再把刮削声独立移回接触区间。旋转纹出现倒退时看[帧率与快门](clay.md)，别直接倒放纠正。

数字手卷交接时附上图像版本、藏品号、授权、画心范围与[镜头表](scroll.json)。用[取景工具](../scripts/scroll.py)先出静帧，核对纸面细纹和目标坐标，再用[配音工具](../scripts/scroll_voice.py)把每句放到对应镜头。改镜长时重算声轨与字幕。详见[长卷取景、录音和实拍](scroll.md)。

多机位交接要保留采集帧率、两处共同标记与额外检查点。按[三机样表](cushion-sync.csv)填写，用[对帧脚本](../scripts/cushion_sync.py)检查误差和重叠区间。查看[回放剪辑与拟音](cushion.md)，区分原速与慢放各自的落点。若赛事源片有断录或补帧，分段查时间戳。

水下调色先确认电平、色域和传递曲线。用[单镜工具](../scripts/depth_color.py)生成离线调色台，导出 33³ LUT 或五项参数，试渲一段已转成 SDR BT.709 的视频。回剪时按源帧对齐，保留原项目音轨。参见[逐镜调色与拟音](depth.md)的工作流程和适用范围。

相机照片做定格时，先查缺号、重复与参照区域。保留原图和摄影表，用[照片序列工具](../scripts/paper_expose.py)生成无声片和逐帧来源表。声音按新排的成片帧号放置，详见[定格拍摄与交付](paper.md)。

室内和建筑外景校正前，保存原尺寸标定帧、两条参考边和原片帧号。用[竖线工具](../scripts/atrium_lines.py)试校一小段，按[门外的光](atrium.md)第 4–5 节核对头尾残余倾斜、保留面积和外缘拉伸。输出为无声画面，放回原时间线时按源帧对齐。

记录时间不等间隔时，用[事件时间表](../scripts/drift_timing.py)把 UTC 放到成片帧。看[慢下来的风眼](drift.md)第五节，学会保留落在两帧之间的事件原时刻。适用于气象、施工延时、展览搭建等有时间记录的资料。

运动变速交付要留下源帧到成片帧的对照。用[单镜工具](../scripts/ramp_own.py)处理自己的短片，或按[林间一跃](ramp.md)第七到九节回读三版画面、检查分轨相加与编码后同步。只看时间线标记无法发现拿错了同长度的视频。

用浏览器按帧输出科普短片、按旁白起点拼接单声道 WAV，见[月相短片制作与验收](lunar.md)。

按帧重建运动混剪用[离地渲染脚本](../scripts/relay.py)，重建产品片用[咖啡脚本](../scripts/coffee_cut.py)。示范分别使用分数与整数帧率，详见[运动](relay.md)与[产品](genre-study.md)两页。

交付可重新剪辑的短片时，见[Blender 时间线与 FCP 7 XML](edit-bridge.md)。附成片拆分、带余量的原片剪辑、重链和尾差检查。

为每首歌建新工程，在工程内分别放原始音频、实拍、版次、Blender 工程、渲染层、达芬奇工程备份与导出。不要把歌曲、缓存或原片写回技能目录。工具脚本相对于 SKILL.md，示例命令从技能目录运行，$job 指向已有的独立工程绝对路径，$blender 指向本机 Blender 可执行文件。

## 素材和节拍

查找素材、核实许可和抽帧见[选片与来源表](footage.md)。为每个强拍写出[镜头接点和逐帧分镜](movement.md)，对齐后再编译。

遇到混合帧率时，把源入帧与成片入帧分开。参考[实拍帧号和混合帧率换算](source-cuts.md)，其中有一套 25 fps 的双镜头练习。计划 [rain-road.json](rain-road.json) 与 [rain-road-paths.json](rain-road-paths.json) 成对使用，不能混用“山川”的笔路。

- 复制选段到剪辑时间线，定义片段首帧为 0，保留采样准确的起点、完整拖尾和原曲动态。用听感配合波形标记人声、鼓瞬态和空拍。副歌前的人声抢拍和鼓点分别记录。对不上时逐字起笔跟唱，场景切换和主形落定跟鼓。
- 找实拍先搜“主体 + 运动 + 天气 + 景别”，再补地名。例：俯视退潮、固定机位、暗沙、阴天。核实候选原始页面、作者、许可网址、商用与改编条件、署名、获取日期、片内使用区间。预览运动方向、主体位置、真实分辨率和水印，排除仅供预览的片段。已提供的歌曲只用于约定范围，不自行公开发布。
- 按可用横向画面选裁切框，先标出人脸、地平线和字的负空间。按原素材运动选整数帧率。左右留出完整收笔，保留一条不被文字挡住的景深线索。若必须采用 23.976 或 29.97，另用对应有理数时间基及达芬奇时间码核对，勿用本整数帧脚本冒充。
- 按 [example.json](example.json) 写 plan.json。毫秒均为片段内绝对时间，in 含、out 不含，同屏多行写进一个 cue。hits 是听过后填写的字词与起音毫秒对，允许词组。drops 为重拍毫秒、主字和切入镜头。subtitle 缺省沿用原文，空串使该句不出底字幕。双语仅按需要添加，换行分隔。原始示例为虚构节奏，不能套给真实歌曲。

```powershell
python scripts/cues.py "$job\plan.json" "$job\cut01"
```

脚本输出时间表 timeline.json、对照表 cuts.csv 和有底字幕时的 lyrics.srt。CSV 供核对，非达芬奇工程。时间量化到最近一帧。Blender 帧 1 对应达芬奇片段相对帧 0。导入时间线若从 01:00:00:00 开始，先定位片段首帧，再加表中相对帧。SRT 同步至相同原点。

## Blender

试渲染、布光、景深、采样与模糊按[渲染与合成实操](finishing.md)选择参数。笔迹场景的采样设置只适用于该独立层。

用 [ink.py](../scripts/ink.py) 时，选帧用 `--render samples --frames 28 29 40`，调质量用 `--samples 16`。生成的工程按相对路径写出 EXR。核对首笔、续笔和隐藏帧时参考[走字实测、参数对照与序列检查](ink-render.md)。

- 选定后按方案分镜建模、布光、设镜头。转场使用实际纵深和物体运动，前后匹配位置、轮廓、透视、明暗与运动向量。实拍留给达芬奇，CG 与笔迹可分别渲染。为景深、反射或遮挡制作必要的遮罩。试片先检查重拍前后与尾字。按试帧大小预估磁盘用量。
- 设计真实笔路，按字逐笔描中心线、调整提按和转折。可从自绘轨迹或获准的手稿提取，必要时单独手修。复杂飞白用不规则断丝或透明纹理。脚本只绘制提供的路径，不识别歌词生成字形。逐字看清实际墨迹，不能拿测试笔画代替成片。
- [paths.json](paths.json) 示范“山川”两字。cue 从 1 数起。offset 是相对句首偏移帧，draw 是行笔耗时帧，0 为即时出现。points 依次给出横纵坐标和半径像素，左上角为 (0,0)，右下角为 (1,1)。rgb 为线性三通道。圆滑曲线遇硬折要拆笔。分辨率变化按画幅重新检查粗细。主字可用多个 draw=0 的路径同帧落下，末端另起一段延长。跨镜笔迹需另设持续区间或在独立 Blender 工程处理。
- 用独立进程运行，输出目录须为新路径。仅测试示例时将 plan.json 和 paths.json 换成 references 内的同名示例（计划文件名为 example.json）。自定义歌曲将示例帧号换成实际重拍帧前后。

```powershell
& $blender --background --factory-startup --python-exit-code 1 --python scripts/ink.py -- "$job\cut01\timeline.json" "$job\paths.json" "$job\test01" --render samples --frames 28 29 40
& $blender --background --factory-startup --python-exit-code 1 --python scripts/ink.py -- "$job\cut01\timeline.json" "$job\paths.json" "$job\ink01" --render all
```

也可用具备 bpy 的 Python 执行同一脚本，省略 Blender 启动参数和分隔符。生成独立 ink.blend 及 Cycles 透明 RGBA 半浮点 EXR 序列。只生成工程可省略 --render。检查帧数、连续编号、首尾透明区和主字完全成形的那帧。参见 [Blender 图像格式](https://docs.blender.org/manual/en/latest/files/media/image_formats.html)。

## DaVinci Resolve

需要逐节点设置浪花遮挡、排查透明黑边或按 timeline.json 回读导出时，见[合成和交付检查](finishing.md)。

需要把画面切点交接给声音剪辑时，参见[分轨、总线和参考混音](fairlight.md)。保留从画面第一帧起的完整 PCM 参考，注明时间线起始 TC 和采样率。声音组应当能在不移动歌曲的情况下独立调整环境声进出。

1. 在新项目先设定画幅、时间线和输出帧率。实拍 V1、动画或遮挡 V2、笔迹 V3、可选字幕置顶、选段音频 A1。按图像序列导入 EXR，核实第一帧和 Clip Attributes 帧率。在时间线按 cuts.csv 标出重拍，检查切点、字的主形和瞬态在同一帧。
2. 根据实际色彩管理选择输入。可用 Resolve Color Management、DaVinci Wide Gamut / Intermediate 工作空间和 SDR Rec.709 Gamma 2.4 输出。确认 Blender 默认线性 Rec.709 原色 EXR 与素材实际标记一致，场景线性 EXR 不再重复应用 AgX。已烘焙显示变换的画面按其显示空间解释。检查预乘 Alpha，黑白两种底色下都要看字边。
3. 先匹配实拍曝光、白平衡、黑位和肤色，再做情绪冷暖、局部光、亮部滚降和适量颗粒。用示波器看暗部层次与高光。笔迹独立调色，勿让白浪吞掉白字或让黄字偏绿。连续播放比较重拍前后明暗反差，确认整段色彩有动机。
4. 在 Deliver 里按选段范围渲染，默认交付横向原比例 MP4、H.264 与 AAC 48 kHz，实际编码依本机可用选项及用户要求。保存工程，按需另存 DRP 和媒体清单。回读最终文件，听人声首尾、逐帧核对主重拍和最后一笔，确认无离线媒体、黑帧、拉伸或声音削波。参考 [达芬奇官方手册](https://documents.blackmagicdesign.com/UserManuals/DaVinciResolveReferenceManual.pdf)。
