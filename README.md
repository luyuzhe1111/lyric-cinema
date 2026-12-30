# 歌词映像 · Lyric Cinema

一个中文视频制作 Skill，覆盖选材、分镜、动作剪辑、科普动画、拟音、合成与交付检查。完整使用说明和各类任务入口见 [SKILL.md](SKILL.md)。

## 先选一个练习

| 想学什么 | 入口 | 实际能做什么 |
|---|---|---|
| 城市夜景与车流 | [借一盏红灯](references/night.md) · [25 秒成片](references/night.mp4) · [五镜图](references/night.jpg) · [10 秒四格对照](references/night-compare.mp4) | 看灯光叠加怎样改变换灯和车辆遮挡，逐帧试四种算法。可以导出参数，渲染自己的镜头 |
| 陶艺与手作纪录 | [手松开时](references/clay.md) · [34 秒成片](references/clay.mp4) · [四组动作](references/clay-cuts.jpg) · [三层位移](references/clay-move.jpg) | 逐帧看刀和手指谁先退出，听四轨拟音，调整转盘帧率。可以换自己的片段测运镜 |
| 博物馆与手卷导赏 | [循红入画](references/scroll.md) · [27 秒无声预览](references/scroll.mp4) · [六镜图](references/scroll.jpg) · [取景表](references/scroll.json) | 从吴彬《迎春图》中找六处红衣，逐帧比较等速横移与分镜取景，换自己的长图试剪 |
| 台球与赛事回放 | [一库入袋](references/cushion.md) · [16 秒成片](references/cushion.mp4) · [可编辑球台](assets/cushion.blend) · [两组切点](references/cushion-cuts.jpg) | 看同一杆球的俯拍与慢放，比较切换机位时的球心位移。也能导入自己的帧号表检验同步 |
| 水下摄影与调色 | [光从哪边来](references/depth.md) · [跟拍四帧](references/depth-camera.jpg) · [三栏对照](references/depth.jpg) | 观察背景位移，比较六镜的调色与拟音。可导入自己的截图、导出 33³ LUT 或处理一段视频 |
| 剪纸定格 | [借一点光](references/paper.md) · [12 秒短片](references/paper.mp4) · [打印纸样](assets/paper-fox.svg) | 学习关节、叠影和多层横移，用摄影表安排停顿，也能检查和渲染自己的照片 |
| 建筑和室内摄影 | [门外的光](references/atrium.md) · [六镜](references/atrium.jpg) · [双画面视频](references/atrium-camera.mp4) · [校正对照](references/atrium-lines.jpg) | 比较推进、变焦、横移、仰摇与镜头偏移。直接试[三维机位](assets/atrium.blend)，或用自己的楼房截图标两条竖线，量出实际取景损失 |
| 气象与地图动画 | [慢下来的风眼](references/drift.md) · [时间对照](references/drift.jpg) · [卫星机位](references/drift-eye.jpg) | 用卫星图和 15 条历史路径记录制作 34 秒竖片、离线地图和两种机位对照。用[时间表工具](scripts/drift_timing.py)处理自己的 UTC 事件 |
| 运动变速 | [林间一跃](references/ramp.md) · [六镜实拍](references/ramp.jpg) · [侧面腾空](references/ramp-speed.jpg) | 保持切点和关键动作不动，比较三种速度分配，按源帧重排拟音。也能用[自己的片段](scripts/ramp_own.py) |
| 自然纪录片 | [借一阵风](references/wing.md) · [三镜观察](references/wing.jpg) · [竖屏对照](references/wing-frame.jpg) | 用枝头、滑翔、群飞三段独立实拍练习取景，拖动裁框调整跟拍，也能[换自己的视频](scripts/wing_own.py) |
| 美食制作 | [少了一角](references/slice.md) · [六镜与切口](references/slice.jpg) · [盘底观察](references/slice-plate.jpg) | 从落酱、伸手或提起披萨开始，比较同一组镜头的不同剪法，导出离线选择并生成 Blender 分轨工程 |
| 舞蹈影像 | [回光](references/afterlight.md) · [两版对照](references/afterlight.jpg) | 用四条芭蕾实拍剪出十八秒竖片，比较原构图和沿落臂推近，换自己的两张截图试着对齐人物与亮点 |
| 三维产品广告 | [刻度 01](references/dial.md) · [灯光对照](references/dial.jpg) | 用 Blender 制作十秒座钟广告，同步看相机环绕与扫光，试三档灯光，核对秒针与滴答声 |
| 人物短片 | [爸，睡了吗？](references/reaction.md) · [三版分镜](references/reaction.jpg) | 比较先看见笑和先读到回复的差别，在同一帧更换对白，练习视线衔接与手势连续 |
| 城市纪实 | [纽约四景](references/city.md) · [画幅对照](references/city-sar.jpg) | 用四部纽约早期影片拆解随车过弯、街角定镜、沿楼仰摇和地铁进站，核验逐帧来源 |
| 科普动效 | [月亮为什么有圆缺](references/lunar.md) | 从两份 NASA 月面数据生成交互页面、20 秒无声视频，再按帧对齐自己的普通话讲解 |
| 运动剪辑 | [离地](references/relay.md) | 对齐拳击、运球与舞者的动作，改变三栏切点，比较同拍和错开 |
| 商品特写 | [一杯咖啡](references/genre-study.md) | 扫描已有素材的内部切点和黑尾，重组五镜十二秒 |
| 叙事和歌词 | [镜头设计](references/direction.md) · [剪辑衔接](references/continuity.md) | 按动作和情绪选择景别，处理实拍、动画与空镜的过渡 |
| 工程交付 | [制作流程](references/production.md) · [剪辑工程互换](references/edit-bridge.md) | 复查镜头、音轨、帧率、颜色标记和素材重链 |

![刻度 01 的两组镜头与三档条形灯功率对照](references/dial.jpg)

![纽约四景的十二个参考画面，馆藏来自美国国会图书馆](references/city.jpg)

![月相动画的八个参考位置。处理自 NASA SVS 的 CGI Moon Kit，LRO / LROC / LOLA 及 ASU 数据](references/lunar.jpg)

## 红灯亮了，为什么绿灯还在

看[第 40 帧](references/night-index.jpg)左上角和右下角。用同样的方法延长光线，在[桥面](references/night-bridge.jpg)留下两道车灯，在[街口](references/night-car.jpg)却让人看穿了车身。这个练习使用四条 Mixkit 实拍重剪，配四轨原创拟音。地点、处理范围、参数和复查方法都写在[夜景车流教程](references/night.md)里。

在含有 SKILL.md 的目录运行下面两行。需要 Python、FFmpeg 和 FFprobe，直接使用仓库内的教学对照片。

~~~powershell
python -m pip install numpy pillow scipy opencv-python
python -B scripts/night_lab.py example night-demo
~~~

打开 night-demo/index.html，点下方灯芯，把窗口从 1 拖到 12 帧。再打开 bridge.html 与 car.html，对照同一时刻的两幅图。用[自己的视频](scripts/night.py)时，可以把灯和标牌恢复成当前帧，并在剪口清空历史。

## 刀已经退了，手指还在瓶口里

[看陶艺师的八个动作](references/clay.jpg)。在含 SKILL.md 的目录运行下面两行。需要 Python、FFmpeg 和 FFprobe。练习直接用已剪好的小样，另有[拍摄与渲染教程](references/clay.md)说明每条原始素材的来源、许可和重剪方法。画面选自八条 Mixkit 实拍，四轨均为后期拟音。

~~~powershell
python -m pip install numpy scipy pillow opencv-python
python -B scripts/clay_lab.py demo --example
~~~

打开 demo/index.html，点“刀退”再点“循环此处”，试着把刮削声推迟 8 帧。打开 demo/wheel.html，试试同一只陶轮从 24 fps 换到 60 fps。若只想做[转盘实验](references/clay-wheel.jpg)，运行 python -B scripts/clay_wheel.py wheel.html 即可，只用 Python 标准库。

## 从岸边到小舟，眼睛留在原地

[看六处红衣](references/scroll.jpg)。在仓库根目录执行下面两行，打开生成的 scroll.html。选“小舟”，点“起幅”，交替点前一帧和后一帧。留意切换前后的红衣位置，再看顶部全景里两人相距多远。可以拖动取景、改镜长、导出镜头表。详见[取景、配音与渲染](references/scroll.md)。原画图像由克利夫兰艺术博物馆按 CC0 开放，馆藏号 1959.45。

~~~powershell
python -m pip install numpy pillow opencv-python
python -B scripts/scroll.py desk scroll.html
~~~

## 同一杆球，换个位置再看一次

[看四组原速与回放的画面](references/cushion.jpg)。在仓库根目录运行下面三行，打开 replay.html。点“碰球”再点“后一帧”，看两路画面能否保持同步。第二条练习命令会生成 sync/checks.csv，内含一处刻意放错的三机标记。详见[分镜、渲染与对时教程](references/cushion.md)。

~~~powershell
python -m pip install pillow
python -B scripts/cushion_lab.py replay.html
python -B scripts/cushion_sync.py references/cushion-sync.csv sync
~~~

## 为什么海水不必调成灰色

![鲨鱼的吻端和背景礁斑在画面中的相对位置](references/depth-camera.jpg)

在仓库根目录运行以下命令，打开生成的 depth.html。先把分界从鲨鱼拖到礁石，比较原图、均值平衡与当前调色。切到海龟看同一种处理对暖色的影响。六张教学样图已内嵌到生成的页面，支持导入自己的图片和导出查找表。跟拍、镜头来源、剪辑、拟音和整段渲染见[完整练习](references/depth.md)。

~~~powershell
python -m pip install numpy pillow opencv-python
python -B scripts/depth_color.py desk depth.html
~~~

## 把萤火虫留在鼻尖半秒

![纸狐狸的触碰与反应](references/paper.jpg)

在仓库根目录运行以下命令，生成离线对照。打开 compare/index.html，先点“碰鼻”，再点“睁眼”。左边每张留三帧，右边按动作调整。换自己的照片拍摄或想重渲成片，见[详细教程](references/paper.md)。

~~~powershell
python -m pip install numpy pillow opencv-python
python -B scripts/paper_compare.py compare
~~~

## 同一扇门，五种机位

![门洞同样大小，近柱会留在什么位置](references/atrium-camera.jpg)

打开[双画面对照](references/atrium-camera.mp4)看门边的柱子，或用 Blender 5 打开[可编辑柱廊](assets/atrium.blend)。要试自己的镜头，在仓库根目录用 Python 3.10 以上生成离线页面。

~~~powershell
python -m pip install numpy opencv-python
python -B scripts/atrium_lines.py desk columns.html
~~~

打开 columns.html，先点“拉直”，再看画面上方少了哪些横梁。可导入自己的截图，沿柱边拖动四个圆点，导出校正图与参数。完整操作、实拍剪口与渲染命令见[门外的光](references/atrium.md)。

## 用离线地图比较两种机位

用 Python 3.10 或更新版本在仓库根目录运行。地图轮廓和 15 条历史记录随仓库提供。输出文件名须未被占用。打开生成的 dorian.html，默认停在 9 月 3 日 12 UTC。点“回起点”再播放，观察大巴哈马岛相对风暴中心如何移动。精确查看登陆用地图下方的两个登陆按钮。手机可以切换机位，导出的 PNG 同时保留两幅图。

~~~powershell
python -m pip install numpy pillow opencv-python
python -B scripts/drift.py desk dorian.html
python -B scripts/drift_timing.py references/drift.csv events.csv --first 200 --last 632 --fps 25
~~~

![多里安的固定与跟随机位，依据 NOAA/NHC 事后分析与 Natural Earth 陆地轮廓重绘](references/drift-map.jpg)

第二条脚本命令只需 Python 标准库。用自己带 utc 列的 CSV 替换输入，按首尾帧和帧率生成事件表。show_from_N 从 0 算起，blender_frame 从 1 算起。可按[教程第七节](references/drift.md)重建卫星镜头、双幅对照和普通话解说版，并把这次历史复盘的事件导入 Blender 时间线。

## 用自己的视频试一次变速

找一条至少 127 帧的短片，先选出需要看清的一帧。示例截取第 0 至 126 帧，把源帧 63 固定到输出帧 42，全镜共 85 帧。用 Python 3.10 或更新版本，准备带 libx264 的 FFmpeg 和 ffprobe。输入须为逐行、方像素、恒定帧率、限幅 BT.709 的 yuv420p 视频。具体检查方式见[林间一跃第八节](references/ramp.md)。

~~~powershell
python -m pip install numpy opencv-python
python -B scripts/ramp_own.py ride.mp4 jump --first 0 --last 126 --pivot 63 --count 85 --m 42 --r 20 --desk
~~~

打开 jump/index.html，点击菱形回到关键帧，缩小动作半径，比较背景的移动。导出 ramp-choice.json 放进当前目录，用新目录保存改动。结果为静音 MP4 与逐帧 CSV。GitHub 包括脚本、教学图和资料来源，六段素材需自行按条目许可获取。

~~~powershell
python -B scripts/ramp_own.py ride.mp4 changed --first 0 --last 126 --pivot 63 --count 85 --m 42 --r 20 --choice ramp-choice.json
~~~

## 拿自己的横片试一次跟拍

准备一条 16:9、恒定帧率、限幅 BT.709 的短片，按[标注示例](references/wing-marks.csv)填写自己的 CSV。在每镜首尾和方向变化处圈住主体。工具在本机生成静音预览页和竖屏 MP4，原片有符合要求的 AAC 时会保留音轨。需要 FFmpeg、ffprobe 和 Python 3.10 或更新版本。

~~~powershell
python -m pip install numpy scipy opencv-python
python -B scripts/wing_own.py horizontal.mp4 marks.csv bird-edit
~~~

用浏览器打开 bird-edit/index.html，拖动白框，再导出手工选择。详细输入规格、换镜标注和重新渲染命令见[借一阵风第七节](references/wing.md)。

## 快速生成互动月相图

在仓库根目录使用 Python 3.10 或更新版本。以下命令会从 NASA 官方地址获取两张公开地图，并在本机生成可以离线打开的网页。生成目录使用新名字。

~~~powershell
python -m pip install numpy pillow opencv-python
python -B scripts/lunar.py moon-demo --maps moon-maps --fetch
~~~

用浏览器打开 moon-demo/lunar.html，点击“对照下弦”。它采用匀速圆轨道模型，用于解释月相成因。查看[渲染和配音步骤](references/lunar.md)了解真实观测的差异、数据出处与文件规格。

## 目录

- [SKILL.md](SKILL.md) 包含工作方式和任务索引。
- [references](references) 存放教程、图例、镜头表和数据说明。
- [scripts](scripts) 存放渲染、剪辑、导出、复查工具。依赖和命令按每个练习的说明安装和运行。
- [assets](assets) 存放页面模板和调色文件。带数据占位符的模板需由对应脚本组装。
- [agents](agents) 存放 Skill 的展示信息。

整体使用时保留目录结构。示例涉及的原片、音乐、录音与大型工作文件按各自来源和授权单独准备。使用第三方资料前核对素材页、署名和许可。
