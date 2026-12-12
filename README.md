# Exuvia · 交互网页复刻

[在线体验](https://works.sugarv.mom/exuvia/) · [全身视角](https://works.sugarv.mom/exuvia/?view=full) · [查看原作](https://threeui.com/exuvia)

这是 SugarV 对 Meng To 在 ThreeUI 上发布的 Exuvia 所做的个人学习复刻。原作的设计、名称和文案归原作者所有。本仓库由 SugarV 独立维护。

用鼠标拖动或在屏幕上滑动，观察黑漆面甲和披风。点右下角的 **Full figure** 切换到全身，转到背面可以看到领口细褶如何过渡到下摆。点左下角改变时间与天气，试试 [黄昏落叶](https://works.sugarv.mom/exuvia/?view=full&time=sunset&weather=autumn) 和 [夜雪](https://works.sugarv.mom/exuvia/?view=full&time=night&weather=snow)。

## 本地运行

在仓库根目录运行以下命令，然后在支持 WebGL 2 的浏览器中打开 [本地预览](http://127.0.0.1:8765/)。

    python -m http.server 8765 --bind 127.0.0.1

Windows 可以双击 start_server.bat。项目不需要安装前端依赖。网页也提供直接打开 index.html 时的内嵌模型回退。页尾的 Draft a brief 只会下载本地文本。

## 项目结构

- index.html 包含页面、相机、时间与天气、玻璃控件和实时着色器。
- assets/figure.js 在运行时生成分节手甲、躯干、护腿及披风，并驱动衣料和接地阴影。
- assets/exuvia_bust.glb 和同名的 .glb.js 包含网页加载的模型及其本地回退。
- blender/build_exuvia_bust.py 是基础模型的 Blender 生成脚本，仅供建模参考。网页直接使用已打包的模型，后续细节由网页代码完成。运行脚本会重建场景并覆盖模型输出，请在单独的项目副本中操作。
- 运行包使用本地字体和贴图。Three.js r172 的许可见 [MIT](vendor/three/LICENSE.txt)，Geist 的许可见 [OFL](assets/fonts/geist-LICENSE.txt)。

## 更新图册

在项目根目录安装 Playwright 并确保本机有 Chrome 后，运行以下命令。脚本会启动临时页面，使用网页里的模型、相机和着色器重新渲染五张 WebP 图，写入 renders 目录。

    node scripts/render-plates.cjs . renders

核对后用这五张图更新 assets/plates。argent-study.webp 用于横向缩略图，argent-moult.webp 用于完整立像。拆解章节的静态图 shell-fitted.png 单独保存，交互拆解直接复用首页装配好的头盔。Blender 基础脚本产生的早期 PNG 不会覆盖网页图册。

## Credits

An independent WebGL study of [Exuvia by Meng To](https://threeui.com/exuvia). The original art direction and text belong to their creators. This repository contains the web implementation and the base modelling script. It does not include the editable Blender scenes.
