---
name: lyric-cinema
description: 策划和制作城市夜景与车流延时、陶艺与手作纪录片、博物馆导赏、手卷短片、赛事回放、水下影像、剪纸定格、建筑空间短片、自然纪录片、城市纪实、档案影像重剪、科普动效、歌词短片、运动混剪、美食制作、舞蹈影像、产品特写、三维产品广告和人物叙事视频，支持车灯光轨合成、信号灯保护、手部动作剪辑、转轮采样、分轨拟音、长卷取景、颜色匹配剪辑、多机位对帧、慢放衔接、水下跟拍、逐镜调色、RGB 示波器与 LUT 导出、纸偶分层运镜、摄影表排帧、照片序列查闪、建筑竖线校正、推镜与变焦对照、横移视差、气象地图动画、卫星延时、按观测时间剪辑、山地车跟摇、动作变速与拟音同步、鸟类跟拍、按主体留白横转竖、工序省略、取片循环剪辑、舞蹈动作衔接、逆光剪影双点对齐、Blender 环绕运镜、金属扫光、反应镜头与视线衔接、竖屏重构图和手机验收。适合按参考保留原曲换画面、用用户提供的局部图做转场、修复镜头衔接、孤独空镜卡点、手写歌词、湿沙刻字、逐笔划沙拟音与海浪冲刷、Blender 动画转实景、达芬奇合成调色、Blender VSE 分轨工程、FCP 7 XML 交接和声画质检。新片可先提问选稿，已有成片按反馈续改。仅查歌词或单纯转写字幕时无需使用。
---

# 歌词映像

以用户当次指示为先。默认中文沟通。根据任务查证资料、选择可用实拍、制作动画、剪辑与调色。仅在需要配歌的作品中核对歌曲与歌词。延续本项目已选偏好，无需每次重问画风。

## 先看这次要改什么

- **续改**。先打开上版成片、工程和用户指出的帧。分清要保留的歌与节奏、借鉴的风格、指定转场、需替换的画面和不再出现的内容。按新反馈更新受影响的区间，向前后各检查一镜。另存新版本，沿用已确定的部分。用户说“后面只要环境”时，排除项一直生效到末帧。
- **新片**。用户希望先聊就针对关键句提问。没有选定方向时按下方流程给两种构思。说“你来设计”、已经选定或给出充分要求时直接制作。催进度时先交能播放且检查过的短片，再整理工程。
- **参考**。优先核对用户链接里的实际剪辑版本。区分歌曲、表演版本、声音片段和画面。保留指定音轨时锁定起点、长度和速度。用原创场景、获准的实拍和用户提供的局部元素重新构图。相同风格可以借鉴景别、节奏和色光，画面内容依照这次授权选择。

## 按题材选择方向

先确定观众要看懂的变化。学习新作品时轮换题材，分别记录实际看片、主创文字和原创练习的依据。夜景先分清要交代的通行顺序和可延长的灯光。手作先找接触、离开和结果露出的帧，按器物区分工序。手卷先辨画心、装裱与展读方向，沿地标或画中单元安排停顿。赛事先交代完整结果，再找需要近看的一次接触，用独立事件验同步。水下影像先找光向、主体和背景参照，区分运动方向与光源位置。定格动画先看接触姿势、保持时间和纸偶枢轴。建筑片先看入口、遮挡物和目的地，分清导览与氛围组接。自然观察先辨明行为、环境和素材关系，美食片先找食材接触与形态变化，人物短片先看眼神、嘴角和手势，城市纪实先核对时空和机位，科普动效先核实变量、时间与模型边界，舞蹈先看支撑脚、手臂方向和动作何时收住，运动片先找起势、离地和卸力，产品片看轮廓、反光与字标谁该先被看见。以下情绪偏好只用于对应的歌词和续剪场景。

优先探索“前面有点可爱，副歌突然只剩一个人和真实天地”的反差。适合的歌词里让人物装作没事，用反复等消息、下意识的小动作泄露焦虑，再让温暖的过去和空荡的现在撞在一起。有手写字的段落可用鼓花快切回忆，让主字和大景同拍落下。纯空镜段让人物与文字同时退场，停在越来越空的环境里。保留安静与爆发之间的落差。按歌词选用，不给每首歌安排相同剧情。具体做法见[镜头设计](references/direction.md)。

用户指定海边的孤独感时沿用已选处理。让字像人亲手划进湿沙，字槽有阴影，沟沿带沙粒。海水冲到哪里就擦掉哪里，退潮后多留一会儿空沙。给观众时间看清原来有字的位置。换场景时也先想清楚，环境经过之后会留下什么变化。

## 按任务找到具体做法

| 当前要解决的问题 | 读哪份文件，产出什么 |
| --- | --- |
| 夜景车流、光轨、延时、路灯重影、暗部车身怎么保留 | [借一盏红灯](references/night.md) · [成片](references/night.mp4) · [四格对照](references/night-compare.mp4) · [换灯反例](references/night-index.jpg)。用[离线练习](scripts/night_lab.py)比较四种叠法，再用[自己的镜头](scripts/night.py)设置步长、保护区域和剪口。 |
| 陶艺、木工、手部示范、工具离开后怎样切、滚轮倒转或声音先入后出 | [手松开时](references/clay.md) · [成片](references/clay.mp4) · [八镜](references/clay.jpg) · [接触与离开](references/clay-cuts.jpg)。用[三处位移](scripts/clay_track.py)检查自己的运镜，试[陶轮实验](scripts/clay_wheel.py)与[四轨拟音台](scripts/clay_lab.py)。 |
| 博物馆导赏、古画手卷、长图转竖屏、相似色块匹配剪辑 | [循红入画](references/scroll.md) · [无声预览](references/scroll.mp4) · [六镜图](references/scroll.jpg) · [镜头表](references/scroll.json)。用[取景工具](scripts/scroll.py)对照等速横移、逐帧改裁框，再按镜长[排列讲解](scripts/scroll_voice.py)。 |
| 赛事回放、台球、同步多个机位、判断接触时刻或高速素材换角度 | [一库入袋](references/cushion.md) · [成片](references/cushion.mp4) · [角度与动作](references/cushion.jpg) · [切点对照](references/cushion-cuts.jpg)。用[离线回放页](scripts/cushion_lab.py)检查切点，或填[三机表](references/cushion-sync.csv)，用[对帧工具](scripts/cushion_sync.py)检查自己的标记。 |
| 水下摄影、鱼群跟拍、青蓝偏色、气泡拟音、RGB 分量与逐镜 LUT | [光从哪边来](references/depth.md) · [跟拍四帧](references/depth-camera.jpg) · [调色对照](references/depth.jpg)。用[离线调色台](scripts/depth_color.py)调截图或渲染一镜，用[镜头表](references/depth.json)与[拟音](scripts/depth_sound.py)[合成六镜](scripts/depth.py)。 |
| 剪纸定格、纸偶关节、照片序列、逐帧停顿、画面闪烁或多层横移 | [借一点光](references/paper.md) · [成片](references/paper.mp4) · [动作和摄影表](references/paper.jpg) · [A4 纸偶](assets/paper-fox.svg)。用[原图检查器](scripts/paper_inspect.py)查缺号和机震，再按[摄影表](scripts/paper_expose.py)剪成视频。 |
| 建筑与室内、仰摇、推进与变焦、横移露出、移轴或校正倾斜楼房 | [门外的光](references/atrium.md) · [六镜与花窗对位](references/atrium.jpg) · [运镜对照视频](references/atrium-camera.mp4) · [三档校正](references/atrium-lines.jpg)。用[自己的截图标线并校正视频](scripts/atrium_lines.py)，或打开[三维柱廊](assets/atrium.blend)换机位。 |
| 气象科普、卫星影像、历史路径地图、固定和跟随机位对照 | [慢下来的风眼](references/drift.md) · 看[画面与时间](references/drift.jpg)和[机位差异](references/drift-eye.jpg)。从[原表提取](scripts/drift_extract.py)[记录](references/drift.csv)，[生成竖片与网页](scripts/drift.py)、[实拍对照](scripts/drift_eye.py)和[双地图](scripts/drift_dual.py)，再[配音](scripts/drift_voice.py)与[复核](scripts/drift_check.py)。换题材时用[通用时间表](scripts/drift_timing.py)把不等间隔事件放到成片。 |
| 运动变速、山地车、侧面跟摇、低角度俯摇或变速后声音对不上 | [林间一跃](references/ramp.md) · [六镜](references/ramp.jpg) · [腾空对照](references/ramp-speed.jpg)。换自己的片用[单镜工具](scripts/ramp_own.py)。示范用[帧表](references/ramp.json)生成[成片与剪辑台](scripts/ramp.py)、[拟音](scripts/ramp_sound.py)与[双幅对照](scripts/ramp_compare.py)，再[回读核对](scripts/ramp_check.py)。 |
| 自然观察、鸟类跟拍、群飞、长焦摇摄或把横幅视频裁成跟随主体的竖屏 | [借一阵风](references/wing.md) · 看[三镜实拍](references/wing.jpg)和[同帧三种构图](references/wing-frame.jpg)。按[镜头表](references/wing.json)[剪横片](scripts/wing.py)，生成[离线观察台](scripts/wing_track.py)，[渲染竖片](scripts/wing_render.py)并[回读检查](scripts/wing_check.py)。换自己的视频用[标注表](references/wing-marks.csv)与[通用裁切工具](scripts/wing_own.py)。 |
| 美食制作、食物特写、厨房跟拍、工序省略或用同一个动作首尾相接 | [少了一角](references/slice.md) · 看[六镜与切口](references/slice.jpg)和[取片观察](references/slice-plate.jpg)。按[镜头表](references/slice.json)[剪两版](scripts/slice.py)，生成[四种开头对照](scripts/slice_compare.py)和[逐帧剪辑台](scripts/slice_lab.py)，再[换开头](scripts/slice_recut.py)、[建分轨工程](scripts/slice_vse.py)、[检查帧序和声音](scripts/slice_check.py)。 |
| 芭蕾、舞蹈短片、逆光剪影、落臂接转身或跨镜对齐两个位置 | [回光](references/afterlight.md) · 先看[五镜与切口](references/afterlight.jpg)，用[镜头表](references/afterlight.json)[剪出两版](scripts/afterlight.py)，[组装逐帧对照和两点构图页](scripts/afterlight_lab.py)，[试用新裁切](scripts/afterlight_recrop.py)并[检查导出](scripts/afterlight_check.py)。 |
| 三维产品广告、钟表、金属特写、相机环绕或条形灯扫光 | [刻度 01](references/dial.md) · 看[机位、灯位和功率对照](references/dial.jpg)，用 [Blender 建模布光](scripts/dial_stage.py)，[合成短片和双画面](scripts/dial_finish.py)，[复测反光](scripts/dial_power.py)，[回读秒针与拟音](scripts/dial_check.py)。 |
| 人物反应、视线衔接、对话插入或同一表情的不同剪法 | [爸，睡了吗？](references/reaction.md) · 看[三版对照](references/reaction.jpg)，按[镜头表](references/reaction.json)安排剪口，用[渲染器](scripts/reaction.py)生成成片与剪辑台，可[重排回复](scripts/reaction_splice.py)或[建立 Blender 分轨工程](scripts/reaction_vse.py)。 |
| 城市纪实、档案蒙太奇、车载跟拍、仰摇或非方形像素 | [纽约四景](references/city.md) · 看[十二幅机位对照](references/city.jpg)和[地铁乘客的比例](references/city-sar.jpg)。按[镜头表](references/city.json)[重剪并生成逐帧查看器](scripts/city.py)，再[对照来源](scripts/city_check.py)。 |
| 做科普动画、双视角讲解、月相模拟或按数据检查渲染 | [月亮为什么有圆缺](references/lunar.md) · 看[八相对照](references/lunar.jpg)，用[生成器](scripts/lunar.py)制作离线演示与视频，按[口播时间](references/lunar-lines.json)配音，再[检查月盘](scripts/lunar_check.py)。 |
| 运动广告、街舞、篮球、滑板、拳击或多人分屏合拍 | [离地](references/relay.md) · 先看[动作分镜](references/relay.jpg)，再用[十段实拍方案](references/relay.json)和[逐帧练习页生成器](scripts/relay_lab.py)拆动作与切点。 |
| 产品广告、咖啡特写、物件定格、人物关系，或想换种视频学习 | [选题与机位](references/genre-study.md) · 看[五镜十二秒](references/coffee.jpg)，用[源片扫描器](scripts/shot_scan.py)找内置硬切与黑尾，再选动作。 |
| 指定同一段歌换画面、局部截图转场、连接生硬，或想要更多孤独空景 | [转场和空镜续剪](references/continuity.md) · 从两张底图对齐动作和光心，按情绪筛镜，验证原音与切点。 |
| 手头只有一句歌词，想选创意 | [四条抖音参考与叙事](references/direction.md) · 确定反复出现的动作和第二次变化，再给两套构思。 |
| 想找实拍或学剪辑 | [实拍候选与 B 站练习](references/footage.md) · 按歌词找片、复查许可，区分封面观察和实际看片。 |
| 想从现成镜头找切入帧、查黑场或处理混合帧率 | [源帧与八秒练习](references/source-cuts.md) · 按视觉动作定位，换算时间线位置。雨窗接雪弯附“走”字笔路和可编译的节拍表。 |
| 想听见沙上落笔和犹豫，等潮水盖过最后一捺 | [听见落笔](references/pen-foley.md) · [波形分镜](references/pen-foley.jpg) · 用[画板](scripts/one_swell.py)加 `--foley` 试听、导出划沙分轨和混音，用[逐笔检查器](scripts/foley_check.py)核对抬笔静音。 |
| 想看“你”一笔笔写完再被冲掉，或让字在长屏避开按钮 | [写完再让浪来](references/swell-pen.md) · 看[七笔和长屏对照](references/swell-pen.jpg)，用[画板生成器](scripts/one_swell.py)加 `--write-on` 导出逐帧余量与剪辑点，做[小尺寸压缩复查](scripts/pen_proxy.py)。 |
| 想看同一道浪先冲走“你”再带走“等”，一直看见水退、沙面露出来 | [一阵浪，两个字](references/one-swell.md) · 先比较[三种摆位](references/one-swell.jpg)。用[双格画板生成器](scripts/one_swell.py)试字与慢拉远，用[逐帧检查](scripts/swell_check.py)核对 288 帧海浪是否连续。 |
| 海水盖住了字位，想看清原来那块沙，或比较定镜与向右移 | [回到空沙](references/clean-return.md) · [四个结尾与同帧对照](references/clean-return.jpg)。用[剪辑台生成器](scripts/clean_return.py)取无字底片回岸，用[残影检查](scripts/plate_check.py)核对导出片的最后 36 帧。 |
| 要把沙字剪进 10、12 或 15 秒，保留两次海浪的原速 | [把等待剪短](references/short-wait.md) · 先比[湿沙、礁石、切近、跳切](references/short-wait.jpg)，用[离线剪辑台生成器](scripts/short_wait.py)保留手写笔迹和海声，按新帧号检查冲净后是否反复。 |
| 需要短视频首尾循环、接缝跳画或海声断一下 | [潮水又来](references/foam-loop.md) · 用[循环渲染器](scripts/foam_loop.py)把连续实拍分置首尾。用[接缝检查](scripts/loop_check.py)读取 MP4 的实际首末帧和声音，生成[双版审片页](scripts/loop_desk.py)。 |
| 沙字冲净后让鸟飞出画面，比较定机和跟拍，或排查慢放卡顿 | [鸟飞走后](references/bird-exit.md) · 用[剪辑脚本](scripts/bird_exit.py)筛除近重复动作，生成三支竖片和离线取景页。调节跟多久，核对翼尖和出画后的空镜时长。 |
| 想自己写一两个字，让浪把“等你”冲成“等”，再冲净左字 | [手写双格与剪辑点](references/wait-studio.md) · 用[生成器](scripts/wait_studio.py)制作离线画板，保存笔迹、冲刷时间表与有声 MP4。用[逐帧验收](scripts/studio_check.py)的 `--frames 480` 检查交付。 |
| 想把沙上的“我们”做成手机满屏，或用截图检查长屏遮挡 | [双字竖版与回忆剪口](references/we-mobile.md) · 从原始沙面[重排和渲染](scripts/we_mobile.py)，[测压缩后的字槽对比度](scripts/we_phone_check.py)，用[离线审片页](scripts/we_phone_desk.py)对照截图并导出逐帧余量。 |
| 让“我们”被冲成“我”，再把最后一个字带走 | [从我们到我](references/we-tide.md) · 用[离线摆位工具](scripts/we_desk.py)分别检查两道浪的范围。[合成脚本](scripts/we_tide.py)支持全程无人慢拉远，或用牵手剪影接回忆版。 |
| 横版海边，第一道浪带走右点，第二道冲净全字 | [两道浪](references/two-waves.md) · 先跟住沙面再累计擦除，比较慢慢拉远与三笔对切。用[双版脚本](scripts/two_waves.py)和[逐帧对照](scripts/wave_review.py)排查退水残字。 |
| 两盏灯熄掉一盏、灯光接月亮，或用自己的截图对齐转场 | [只剩一盏灯](references/lamp-moon.md) · 用[对位工具](scripts/light_match.py)算最低倍率和偏移，用[雪林练习](scripts/lamp_moon.py)做局部熄灯、黄昏转夜与慢慢拉开。 |
| 想让冲净的海滩变成床头照片，画面最后只剩空房间 | [床头的海](references/sea-picture.md) · 用[合成脚本](scripts/sea_picture.py)从三条边重建画框，对比慢慢拉远和直接切空床。用[离线审片页生成器](scripts/picture_lab.py)分轨试听海声与房间声。 |
| 想让最后一笔迟一点落下，保留手写节奏或存草稿 | [最后一点，等一等](references/last-dot.md) · 只让笔停，海水继续走。用[逐帧表](scripts/last_dot.py)倒算读字余量，比较原速、六帧停顿和自写节奏。 |
| 想边看海浪边试听自己的声音，比较画面早晚几帧 | [潮声与落点](references/sync-desk.md) · 用[离线试听台](scripts/sync_desk.py)标记声音与画面差值，导出 CSV 和审片字幕。用[对照渲染](scripts/sync_proof.py)生成 A/B 片，保留同一段声音。 |
| 想让冲刷节点跟歌曲重音对齐 | [歌曲节拍定位](references/beat-mapping.md) · 先从 WAV 提取候选能量峰，再把右点初触、整字过半和沟沿清空与歌曲试听比对。用 [beat_map.py](scripts/beat_map.py) 输出候选帧，不自动改动水面。 |
| 要在浏览器里写一个字，让海水冲净并直接保存有声 MP4 | [写一个字给海](references/sand-studio.md) · 用[网页生成器](scripts/sand_studio.py)组装 312 帧离线编辑器。试笔顺、定镜和拉远，量退潮残影，再用[成片检查](scripts/studio_check.py)核对帧与声音。 |
| 想用自己的手写字，或让一股斜浪分笔冲掉“心” | [斜浪与试写](references/slant-tide.md) · 比较定镜与拉远。用[试写页](scripts/foam_lab.py)、[浪线提取](scripts/foam_line.py)、[沙字合成](scripts/slant_tide.py)与[亮度序列](scripts/foam_matte.py)保住字槽，检查退潮残影。 |
| 想把字写进湿沙，让海水冲掉并留下空镜 | [潮退以后 · 沙字与浪线](references/tide.md) · 做凹痕、侧光、永久冲刷和退潮声。用 [tide.py](scripts/tide.py) 输出遮罩、逐帧表和合成。 |
| 字像墨迹、沟沿太亮，或想对比不同光向 | [留在沙上的光](references/wet-sand.md) · 按[湿沙侧光配置](references/wet-sand.json)重算阴影与反光。用[离线对照页生成器](scripts/sand_compare.py)在五帧间切换、比较八组设置，确认浪退后没有残影。 |
| 想先看“心”一笔笔刻进沙里，再被浪冲掉 | [落笔，潮来 · 动态沙字](references/trace.md) · 按四笔落点重建字槽、给提笔留静音，核对收笔到水来的间隔。附 [43 帧笔路](references/trace-strokes.json)和[分轨脚本](scripts/trace_sound.py)。 |
| 想用温暖动画接孤独实拍，或让小船随水面浮动 | [寄不出的信 · 纸船接沙字](references/paper-boat.md) · 用 [paper_boat.py](scripts/paper_boat.py) 搭折纸和水面，追踪红心减速的位置，再用 [boat_edit.py](scripts/boat_edit.py) 检查切到“心”时视线要移多远。 |
| 想从脚步跟拍切到已写好的沙字，或比较落脚前后两刀 | [最后一步](references/step-cut.md) · 固定声音与退潮时刻，只改 11 帧。用[双版剪辑](scripts/step_cut.py)、[可调切点工程](scripts/step_roll.py)和[并排慢放](scripts/step_notes.py)练习。纯空镜仍用湿沙版。 |
| 退潮后接远景、换镜时亮度突变，或要核对非整数帧率切点 | [空沙接远海](references/coast-cut.md) · 比较四个入点，用 [coast_cut.py](scripts/coast_cut.py) 测量前后反光，按同一帧号检查声音。 |
| 想把空沙反光接到水面、抬头看远山，或决定叠化几帧 | [水光相接](references/glint.md) · 先对齐两条亮带，再看[硬切与长短叠化对比](references/glint.jpg)。用[转场脚本](scripts/glint.py)重剪或测自己的亮带位置。 |
| 想比较留在岸边和飞向远海，或判断空镜是否动得太快 | [潮退之后 · 两个结尾](references/endings.md) · 统一开头和声音，再选末镜。附七条海岸素材实测、[双版剪辑](scripts/two_endings.py)和[画面运动测量](scripts/sea_motion.py)。 |
| 同一镜内有两个分开的关注点，想竖屏先看空座再看雨滴，或只要手机沙字版 | [从空座到潮水](references/window-pan.md) · 按[关键帧](references/window-pan.json)移动裁框，切海边后停住。用[取景工具](scripts/window_pan.py)检查每帧余量，或[制作离线对照页](scripts/window_lab.py)。 |
| 想满屏看清字，或担心裁掉人物、笔迹和反光 | [逐镜竖屏取景](references/portrait.md) · 对照完整横幅与满屏构图，用 [portrait.py](scripts/portrait.py) 验算每个镜头可用的裁切位置，保留原音。 |
| 需要在手机上保留完整横幅 | [抖音竖屏交付](references/vertical-delivery.md) · 保留清晰横画幅，用同片虚化延展填充上下，检查手机安全区和竖版切点。 |
| 想检查封面、手机小屏可读性或低码率压力 | [移动端封面与压缩验收](references/mobile-qc.md) · 生成独立封面和本地低码率代理，区分本地压力测试与平台实际转码。 |
| 推近时字在滑、想测平面跟踪或判断何时停镜 | [沙字缓推与跟踪实测](references/shore-push.md) · 分开检查地面运动与浪花遮挡。用 [plane_track.py](scripts/plane_track.py) 导出跟踪矩阵，按四角和字心验收。 |
| 不知道镜头怎么动、鼓点怎么切 | [运镜与逐帧剪辑](references/movement.md) · 标记人声与重拍，量前后镜头的接点，给出机位、焦点、字框和切点。含“山川”逐帧练习。 |
| 想在车里先听到海，再切回沙上的“心”，或让雨珠随车窗受光 | [雨停以前，潮退以后](references/cab-rain.md) · 看[灯光和浪线的剪口](references/cab-rain.jpg)，用[雨窗合成](scripts/cab_rain.py)和[两镜剪辑](scripts/cab_shore.py)调整海声提前量，保留退潮后的空沙。 |
| 想从玻璃雨滴移焦到远处，或用无人电话亭表现等待 | [没有拨出的电话](references/rain-booth.md) · 先听雨声再切画面。用 [focus_pull.py](scripts/focus_pull.py) 分开量前景变虚和主体变清，附[三镜剪辑](scripts/rain_booth.py)及[带标记的教学视频脚本](scripts/booth_notes.py)。 |
| 要让门框掠过、空位逐渐显露，或检验三层视差 | [茶凉以后 · 横移实测](references/reveal.md) · 用 [reveal.py](scripts/reveal.py) 建立独立 Blender 场景，按门边投影和实际画面对齐歌词。 |
| 想继续剪沙滩或雨夜样片、单独调整音效、交付 Blender 工程或达芬奇 XML | [一个字消失以后](references/edit-bridge.md) · 先看[关键帧与波形图](references/edit-bridge.jpg)，再按[沙滩](references/sand-edit.json)或[雨夜](references/booth-edit.json)建表。重链素材，核对分轨、剪口和尾部静音。 |
| 已有选定方案，要建立工程 | [制作与交接](references/production.md) · 编译时间表，按笔路出透明字层，再进达芬奇。 |
| 手写字有缝、收笔抖动或需要检查透明序列 | [手写字层实测与复现](references/ink-render.md) · 对照同一帧的采样效果、检查实际出字帧，用 [check_ink.py](scripts/check_ink.py) 查漏帧和透明区间。 |
| 合成穿帮、调色跳变、渲染或交付检查 | [渲染与合成实操](references/finishing.md) · 先试最难的半秒，再核对整片。用 [review.py](scripts/review.py) 抽查素材或导出。 |
| 想让海水冲走字的同时带走暖色，或检查调色后沙粒和高光 | [潮退，色凉 · 动态调色](references/ebb.md) · 用[银蓝色 3D LUT](assets/ebb-silver-33.cube)和[逐帧强度脚本](scripts/tide_grade.py)对齐冲刷过程，再用[调色前后对照](scripts/grade_check.py)测字位和亮度。 |
| 想让下一镜的风声先来、上一镜的雨声延续，或检查声画同步 | [Fairlight 声画剪辑与分轨交接](references/fairlight.md) · 对齐环境声、音乐与字幕，用 [check_mix.py](scripts/check_mix.py) 回读音轨、真峰值及相对参考混音的偏移。 |

只要求某个环节或维护技能时，直接处理该环节。新片尚需选择方向时沿用下面的选稿流程。用到的数值均要说明是实测、计划还是建议试值。未听过的歌曲不猜时间，未看过的片段不写成实测分镜。

## 城市夜景与车流

先保留原速，再决定哪一镜值得延长灯光。桥上看线条，用护栏检查重影。街口看换灯和车辆遮挡，先核对当前帧。分开试步长和窗口，剪口清空旧影，必要时把信号灯和标牌恢复成当前画面。移动机位检查近远视差，多地点选辑标明时空关系。对照[桥面](references/night-bridge.jpg)与[蓝车](references/night-car.jpg)，按[完整教程](references/night.md)复核声音和取帧。

## 手作纪录片

先标出工具触碰、工具离开、结果完全露出的画面。收住接触声后，给观众时间看清边缘或纹理。分清器物和工序，同场景的不同成品可能来自不同次操作。用前景、工作面和后墙三处固定参照比较位移。旋转纹样看似倒退时，找转盘上独特的标记，核对拍摄、抽帧与播放速度。见[手松开时](references/clay.md)和[帧率对照图](references/clay-wheel.jpg)。

## 博物馆与手卷导赏

先核对馆藏号、数字图版本和使用条件。分清画心全景、装裱和局部。用方向明确的地标连接相邻位置，跨越大段画面时以全幅定位条提示距离。若用同色衣服接镜，给观众留出辨认新场景的时间，别暗示不同人物有连续行动。确认细线移动时是否闪烁、题跋能否读完、讲解与实际可见的细节能否对上。见[循红入画](references/scroll.md)和[吴彬《迎春图》工作图](assets/scroll.jpg)。

## 赛事与多机位回放

先保留交代场地、动作和结果的原速镜头。回放要清楚标出，说明近景能解答哪一处疑问。分开记真实采集速率、文件播放速率与成片速率。两处共同事件定位，另找一次接触独立复核。先查时间，再查换机位前后的主体、背景地标与运动方向。若原片不足以判断先后，标明不确定性。见[一库入袋](references/cushion.md)和[可编辑球台](assets/cushion.blend)。

## 水下摄影与逐镜调色

跟拍先选一个能认出的背景点，再量主体到画边的余量。把同框、独立观察和补拍分开，勿用反应镜头虚构相遇。调色前分别查近处主体、远处水体和气泡反光。先确认源片电平和色彩空间，再比较整镜均值平衡与逐镜处理。每镜在头、中、尾查红色层次、高光和水体是否跳色。没有同光参照就注明创意调色。见[光从哪边来](references/depth.md)里的四帧标记、六镜参数与检查步骤。

## 纸偶与定格摄影

用一张画所占的输出帧数来安排快慢。先确定接触、反应、离开三张关键画和不可移动的切点。触碰前后可逐帧换画，静止时单独留一张。分清角色停住、整幅停住和声音继续。拍摄前固定曝光和纹理参照，重复摆位前检查原始照片。多层横移分别检查近叶、角色和远景。见[借一点光](references/paper.md)的实拍步骤与数字验证。

## 建筑空间与运镜

先确定观众需要认路、感受高度，还是观察材料。导览保留楼层、转弯和穿门依据，氛围片可接相似形状并注明地点关系。用前景和远景两个参照区分推进与变焦。横移等遮挡让开再切。仰摇时看目标怎样下移。要校竖线，先找两条确实直立的边，比较头中尾的第三条边和裁掉的内容。别把设计的斜面强行拉平。参见[机位控制、剪辑与校正](references/atrium.md)。

## 运动镜头里的速度变化

先用原速确认动作，再定每镜起止和必须看清的一帧。把身体和背景分开看，确认相机什么时候跟上、什么时候放手。动作附近优先保留连续帧，加速尽量放到前后方向稳定的部分。固定总时长时，腾空留得越长，入画和远去需要跨过的帧就越多。先做匀速对照，逐帧看树干和轮廓。速度改完，按新帧表重放拟音。赛事记录另留原时序版本，别用变速片推算真实成绩。

## 自然观察与跟拍

先分清作品要记录一次真实行为，还是并列几段不同观察。保留原始时间、地点和声音的证据。不同素材并排使用时避免暗示捕食、应答或同一事件。拍鸟预先决定跟摇或等它飞出，保持距离，避免诱拍和追赶。改竖幅时分别检查面向、画面内位移与背景漂移，再给运动方向留空间。群体镜头围住最外侧的个体，装不下就保留宽景。

## 美食制作与工序省略

先写清观众要学会做菜，还是只需看懂食材的变化。教程补全分量、时间和火候。短片保留首次接触、一次有代表性的动作和手撤开后的结果。俯拍看分布，低机位看落下的轨迹，食物离开台面再跟。换开头时给每个版本保留同一段素材和同一套分轨，比较观众先看清手势还是先看见结果。检查循环要看尾帧与首帧，还要回看片内被移走的那一刀。

## 舞蹈影像与动作匹配

先明确是记录舞步还是表达动作的感觉。演出记录先保住从头到脚的完整舞句，核对支撑脚换边、膝盖缓冲和手腕收势。短片可以用脚尖起势、手臂上扬、影子退场串联不同素材。剪影换镜时同时盯头部和灯光，调完位置再看双肩、手肘和下一步的方向。只看得到上半身时，不推断真实重心或哪只脚在承重。

## 三维产品广告

要让人看到侧壁厚度，先固定灯位，绕物件拍一条。要让人看到表面光泽，锁住相机和产品，只移动一盏长条灯。两条从同一构图出发，挑两个固定刻度和一块字标作参照。读字最困难的一帧先单独调光，再看前后帧有无明暗跳变。交付前用实际导出的画面复查机械动作，听拟音是否落在动作上。

## 人物反应和对话插入

先写清人物看到了什么，观众在哪一刻得知。选一处细微表情和一个容易辨认的大动作，检查插入镜头会挡住哪一段。比较时先锁人物和声音，仅移动插入时间。再固定位置换内容，分开记录画面事实与可能的理解。纪实采访需要核实反应与事件的真实关系。

## 城市纪实与档案剪辑

分开记录拍摄时间、发行时间和数字副本规格。先用建筑、站牌等静止参照判断机位，再决定跟拍、摇摄或固定观察。跨地点或跨年份时，交代每段来源和时间关系，避免暗示同一趟旅程或没有证据的因果。先核对像素宽高比和实际时间戳，保留可追溯的帧号。单独确认后配声音的来源与用途。

## 科普与数据动画

先把观众需要理解的变化写成一句话。分开记录来源给出的事实、为示意省略的因素和渲染选择。先对关键位置做计算与无材质预览，再加纹理、灯光和中文解说。检查成片时把已解码的关键帧和原始变量表逐项对照。若用户指定数据集，以该版本和单位为准。

地图和延时影像先分清观测时间、素材播放时间、成片时间。展示路线变化时保留地理参照，观察内部纹理时再切到跟随。要比较相同时间内的位移，保持镜头比例和时间压缩倍率一致。用时间戳定位附加记录，别按表格行数等分。回看发布版上的时间、地点、历史或预报标识和来源是否可读。

## 歌词新片需要选稿时

1. 试听指定版本，核对原唱、翻唱或混剪中实际唱到的字。标出起唱、气口、拖音、首次明显进鼓、最强转折和尾音。只有歌词时先按句给构思，时间标为待听音。缺选段时可提议最合适的一段并说明理由。只问确实会改变方案的问题。
2. 用一句话写清“谁的感受，因哪个词发生了什么变化”。读[四条参考与镜头设计](references/direction.md)。按歌词选择叙事、笔迹、色彩和材质。优先横画幅，依主体运动、可用素材和文字留白决定比例。主动围绕关键句和进鼓瞬间问一两道有画面感的问题，把回答用于两套构思。
3. 给 **A、B 恰好两个可选择的构思**。标题用具体意象。每套写开场动作、贯穿物、主景与关键字如何同帧落下、尾镜如何收住、拟用画幅、Blender 部分、实拍需求及难点。用 3–5 个有时间或歌词锚点的镜头描述观众真正看到的变化。两套在叙事视角、转场逻辑或空间尺度上有实质差别。推荐其一并解释歌词依据。已有合适素材可列带链接的候选，未找到的明确写成拟寻找。
4. 问用户选 A、B 或怎样混合，随后停下。选定前只做试听、素材调研和文字分镜，不启动画面渲染。用户已明确选定或授权代选时直接继续。选定后不再要求重复确认同一决定。

## 歌词方案选定后制作

1. 按[制作与交接](references/production.md)建独立项目目录。查验实际可用的 Blender、DaVinci Resolve、存储和素材。用视频理解工具或可靠的本地视听方法检查歌曲和候选片段。搜索实拍时核实来源页面、具体授权、可否修改与发布、署名和画质，保存来源表。未获可用素材时替换候选或提出原创镜头方案。教学参考只用于分析。用户指定且可用的音频和截图按约定范围使用。
2. 每句定主动作、字形、景别、颜色、转场动机和时间。用 [cues.py](scripts/cues.py) 编译对齐表。给需要大字的段落安排主字随重拍落定，余笔随人声走。纯空镜段只在表中标记歌词和节拍，关掉可见字层。歌曲无鼓时用对应的音乐重音或释放心绪的换气点。未选部分不混入成片。
3. 用 Blender 实际搭建和渲染原创部分。可用 [ink.py](scripts/ink.py) 生成独立透明笔迹层。先试渲染关键帧和转场小段，检查笔顺、字形、相机、透视和接景，再完成序列。优先用达芬奇做实拍剪辑、合成、镜头匹配、调色和最终渲染。若本机无法使用且用户没有限定软件，用可用的 Blender、OpenCV 或 FFmpeg 继续完成，交付时说明实际工具与可编辑范围。
4. 回读实际导出，检查首尾、转场前后、字形、声画同步、颜色和音轨。按[续剪复核](references/continuity.md)合并时间表、手选帧和切点抽查。要求原音不变时，先核对编码数据再检查同步。交付用户所需的成片、可编辑工程、对应素材清单与署名。区分构思、试片、已渲染序列、已调色成片。
