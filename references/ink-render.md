# 手写字层从控制点到可回读的 EXR

先看样张理解主形、续笔与边缘，再用第二节出帧。第三节查序列，第四节针对接缝、锯齿和透明问题修正。最后一节给出素材练习和替代方法。练习使用原创“走”字，实际歌曲沿用用户选定的分镜和自有笔路。

![第 76、93、101 帧的走字及 2、16、128 次采样对照](ink-proof.png)

## 一、先确定观众在哪一帧看到什么

[雨窗接雪路](source-cuts.md)的片段使用 25 fps。下文 B 是 Blender 起始于 1 的帧号，F 是成片起始于 0 的偏移。雪路镜头从成片 F75 切入，源 F224 对齐 B76，所以雪路区间内的源帧号为 B+148。这个偏移只适用于本练习。

**实测环境。** Blender 5.2.6 LTS 的 Python 模块 bpy，Cycles CPU，1280×720，正交相机，透明背景，16 次固定采样，不降噪，ZIP 无损压缩的 HALF RGBA。完整 200 帧约 4.50 MiB，其中 108 帧有笔迹。简单透明背景使文件很小，不能据此估算带灯光和材质的实景层。

| B 帧 | 成片 F | 对应雪路源帧 | 检查结果与处理 |
|---|---|---|---|
| 75 | 74 | 雪路还没出现 | 字层全透明。底字幕是独立的 SRT。 |
| 76 | 75 | 224 | 七笔主形同帧落下，左上角可见范围 x=153–363、y=65–314 像素。 |
| 84–86 | 83–85 | 232–234 | 第 85 帧续捺开始走，前端先在原有笔画里面移动。这几帧外轮廓仍相同。 |
| 87 | 86 | 235 | 首次量到覆盖面积增加。若要严格卡在听见辅音的那一帧，应对齐这个可见变化。 |
| 93 | 92 | 241 | 外接框最右侧到 x=406，收笔从主体向右伸。 |
| 101 | 100 | 249 | 续捺结束，外接框 x=153–467、y=65–316。此处与 B183 的 RGBA 数组逐像素相同。 |
| 183 | 182 | 331 | 最后一帧有字。 |
| 184–200 | 183–199 | 332–348 | 17 帧全透明，保留约 0.68 秒空路。 |

本轮用实际 EXR 叠在雪路 F224、241、249、316、331、332 上核对布局。用线性预乘合成、近似 sRGB 预览，字没有遮挡车身与弯道。此检查只看位置与遮挡，最终颜色仍取决于达芬奇项目的输入和输出变换。

## 二、从零复现

从技能目录打开 PowerShell。$job 为项目文件夹的绝对路径，$blender 为 Blender 程序绝对路径。命令使用新目录。只检查已给定的示例时，无需准备一首歌。实际歌曲遵循先选方案再制作的约定。

```powershell
python scripts/cues.py references/rain-road.json "$job\cut01"
& $blender --background --factory-startup --python-exit-code 1 --python scripts/ink.py -- "$job\cut01\timeline.json" references/rain-road-paths.json "$job\ink-test01" --render samples --frames 75 76 84 85 86 87 93 101 183 184 200 --samples 16
```

1. 先看 B75、76 和 B183、184。进出各差一帧时先查片段起点，确认没有把 Blender B1 放到达芬奇偏移 1。
2. 看 B85、86、87，再看 B93 和 B101。先认字，再查接缝，最后判断末笔在音乐上够不够快。若只需改笔势，在 paths 的副本中改点，再输出到新的试片目录。
3. 样张过关后跑全段。使用 bpy 的独立 Python 环境时，用下面第二条替代第一条，二选一。保存工程需 Blender 或与当前 Python 匹配的 [bpy](https://pypi.org/project/bpy/5.2.6/)，普通 Python 只需用于 cues.py 与质检。

```powershell
& $blender --background --factory-startup --python-exit-code 1 --python scripts/ink.py -- "$job\cut01\timeline.json" references/rain-road-paths.json "$job\ink01" --render all --samples 16
# 或在具备 bpy 的独立 Python 环境中执行
python scripts/ink.py "$job\cut01\timeline.json" references/rain-road-paths.json "$job\ink01" --render all --samples 16
```

- `--render samples` 选择只渲几帧，后面用 `--frames` 指明 B 帧号。`--samples 16` 调每像素采样量。只要可编辑工程时省略 `--render` 和 `--frames`。
- 脚本输出 ink.blend 与 ink_0001.exr 等文件。工程内场景名 Lyric Ink，渲染路径为 `//ink_####.exr`，相对工程所在文件夹。工程移到新目录后可在那里重渲。默认禁止覆盖，改参数后请换空目录，防止新旧字层混在一起。只有若干张样帧的文件夹不应直接当成连续序列。
- 不要在已有工程的交互会话中执行整个脚本。它创建并切换场景、保存独立工程。打开示例时确认活动场景是 Lyric Ink，避免渲到默认立方体。

## 三、把序列读回来

[check_ink.py](../scripts/check_ink.py) 针对本技能生成的单层 HALF RGBA EXR。依赖普通 Python 中的 NumPy 和 OpenEXR 3.3 以上，实测 OpenEXR 3.5.5。可在项目环境中安装。无需重装 Blender。OpenCV 构建可能没编入 OpenEXR，这时添加环境变量也不会获得支持。

```powershell
python -m pip install numpy "OpenEXR>=3.3"
python scripts/check_ink.py "$job\cut01\timeline.json" references/rain-road-paths.json "$job\ink-test01" "$job\qc-test01" --frames 75 76 84 85 86 87 93 101 183 184 200
python scripts/check_ink.py "$job\cut01\timeline.json" references/rain-road-paths.json "$job\ink01" "$job\qc01"
```

- 选帧检查只查给出的 B 帧。完整检查核对 B1 到 B200 是否都有文件，额外的同名前缀帧也会报错。检查尺寸、通道、半精度、有限值、Alpha 范围、文件头 Frame 与文件名的一致性，以及有笔迹与无笔迹的计划区间。错误返回码为 2。不会删除、覆盖或补造任何 EXR。
- report.json 的 errors 是明确问题，inspect 是待看项。起笔尚未完成时完全透明可能因为笔尖太细。笔迹碰到边界也可能是刻意的出画，先看图再决定。脚本发现某段该有字时整帧为空，会在已有笔画完成后报错。若多笔中只少了一笔而其余仍有像素，须靠人工识字和样张比对。
- ink.csv 的 visible_pixels 是 Alpha 大于 0 的像素数。alpha_area 为全部 Alpha 求和，把半透明边缘按覆盖率计入。bbox 按左、上、右、下记录有覆盖的边界像素，右下均含。全透明帧是空数组。samples 和 color 来自可用文件头，缺时留空。读取不到帧率元数据时明确按 timeline.json 设定帧率，另查序列长度与音频。
- 退场快一帧时先核对 SRT 的 out 不含结束点。paths 的 stroke 延续到 cue.last 的 B 帧，隐藏关键帧在 last+1。比如本例 7320 ms × 25 / 1000 = 183，因此成片 F183 已经无字。不要给 200 帧的序列再补一帧黑场。
- 需要复查成片的实际画面时改用 [review.py](../scripts/review.py)。合成后的实景即使没有任何文字也可能整帧不透明，不能拿 EXR 的空帧规则检查视频。

## 四、修接缝和锯齿的顺序

### 接头总有一道黑色细缝

1. 在黑底、白底和单通道 Alpha 下看同一个区域。若 Alpha 轮廓里也有向内的小缺口，先修几何。若只在叠底后显暗，先查预乘解释。
2. 原练习两段笔路都止于或起于 (0.271,0.430)。两段倒角曲线，各自的端面方向不同，共用一个点仍可能漏出小楔形。本轮高采样下缺口也存在。
3. 保留七笔主形，续捺起点改为 (0.267,0.429)，半径 5 px，再经过 (0.277,0.431)，半径 5.25 px。第一点向左覆盖约 5.12 px，向上约 0.72 px。令前一笔与后一笔有共同的切线趋势，先找一处粗段藏接头。不要把交接位置放在最尖的飞白处。
4. 回读 Alpha，确认重叠没有形成鼓包。重叠会把可见变化推迟，本例是 2 帧。若必须在 B85 首次肉眼看见变化，可把 offset 从 9 试改到 7，同时将 draw 从 16 试改到 18 保住结束帧，再测一遍。曲线插值改变后可见延迟也会变。

### 边缘呈台阶或发闪

这组对比只改每像素的采样数。固定几何、镜头和随机种子，关闭自适应采样、动画种子和降噪。取修正后的 B101，以 128 次采样帧中 0 < Alpha < 1 的 4082 个像素为共同区域。每个试验帧在该区域与对照帧逐点做差取绝对值，再算均值。128 仅作本次对照。时间为本机单帧一次测试，含写盘。

| 每像素采样 | 实测不同 Alpha 值数 | 边缘平均绝对差 | 单帧约用时 |
|---:|---:|---:|---:|
| 2 | 3 | 0.1418 | 0.056 s |
| 8 | 9 | 0.0535 | 0.127 s |
| 16 | 17 | 0.0318 | 0.219 s |
| 32 | 33 | 0.0190 | 0.406 s |
| 128 | 129 | 对照 | 1.528 s |

本例从 2 调到 16 后边缘差值下降约 78%。脚本默认 16，快速看节奏可用 2 或 8。极细笔画在手机尺寸时断时续，优先看是否只有半像素宽，适当加粗或调整光暗对比，再考虑 32。提高采样不能修复路径断开、遮挡错误或错误的色彩解释。对静止画面比较两个 Hold 帧的像素，避免用 EXR 整文件散列判断，两帧文件头的时间和帧号本来就不同。

### 去达芬奇前最后看一遍

给 EXR 选择正确的输入空间。此例头部标记 lin_rec709_scene，按实际配置识别场景线性 Rec.709 原色。半透明处的 RGB 已预乘，默认墨色线性 (1,0.75,0.025)。Alpha 约 0.5 时可对照像素约 (0.5,0.375,0.0125,0.5)。有颜色但边缘发乌时，先查重复乘 Alpha。取样时用原始线性数据，避免受监看变换影响。再按[调色和合成](finishing.md)检查合成边缘与实拍。

## 五、针对问题选教程

以下 4 个 B 站链接于 2026-12-22 查阅公开页的作者、标题和简介。练习是针对本技能设计的，未将教程片段或插件打包。

- [大宝子吃烙馍 · Dynamic Paint 手写签名](https://www.bilibili.com/video/BV1Pq4y1B7fh/) 适合研究笔尖实际接触物体时的写法。例如果字要留在折起的纸上，先给纸做连续 UV、检查画布分辨率和笔尖碰撞范围，再缓存接触过程。折纸后检查墨是否跟纸面走。仅屏幕落字用本例正交字层即可。
- [读书当饭吃 · Cycles 采样介绍](https://www.bilibili.com/video/BV1VL4y1N7Yx/) 适合比较采样与耗时。页面说明为 Blender 3.1，当前接口参考 [Blender 5.2.6 的 Cycles 属性](https://github.com/blender/blender/blob/v5.2.6/intern/cycles/blender/addon/properties.py)。只改一个变量，保留同一帧同一区域的比较图。
- [发霉的红地蛋 · 在达芬奇处理 Blender 渲染的 OpenEXR](https://www.bilibili.com/video/BV1MX4y1N7G6/) 适合核对序列导入和合成。先用完整的短序列验证首帧、帧率和 Alpha，再安排长镜头。
- [迷惑龙 · 达芬奇导出透明通道素材](https://www.bilibili.com/video/BV1tV4y1271m/) 可用于交付前选格式。按接收软件能力测试一小段带 Alpha 的文件，重新导入覆在黑白底上再验。只交付成片时另输出普通观看版。

数据读取与通道结构参考 [OpenEXR Python 模块](https://openexr.com/en/latest/python.html) 和 [OpenEXR 技术说明](https://openexr.com/en/latest/TechnicalIntroduction.html)。读取脚本只用于本地可信的自渲染字层。
