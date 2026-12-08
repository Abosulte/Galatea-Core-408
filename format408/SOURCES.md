# 408 资源来源

| 组件 | 来源 |
| --- | --- |
| 项目基线 | [Noctfom/Galatea-Core `66b5fdf`](https://github.com/Noctfom/Galatea-Core/tree/66b5fdf8c9c6972380ebbd3d2a84c6818046b219) |
| 决斗内核 | [Fluorohydride/ygopro-core `5b97f8c`](https://github.com/Fluorohydride/ygopro-core/tree/5b97f8c4fb567c4e71716f5e11ba0e2a172b1981) 和本目录的 `core.patch` |
| Lua 运行时 | [Lua 5.4.8](https://www.lua.org/ftp/lua-5.4.8.tar.gz)，下载摘要见构建脚本 |
| 408 卡库、禁限表和基础卡片脚本 | 用户提供的 `408环境资源`，卡库原样复制，禁限表文件更名为 `lflist.conf` |
| Lua 公共库 | [Fluorohydride/ygopro-scripts `032545d`](https://github.com/Fluorohydride/ygopro-scripts/tree/032545d1b1911be036e1017202eba4fdca112fe7) 的 `constant.lua`、`utility.lua`、`procedure.lua` |
| 旧效果覆盖层 | [Abosulte/ygopro-scripts `a201882`](https://github.com/Abosulte/ygopro-scripts/tree/a201882fa36797b5e427a60991611b0d55349ea2) 的 16 个卡片脚本，采用实际核对后的旧效果版本 |
| 代码语义编码器 | [sentence-transformers/all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)，版本和权重指纹见 `code_embeddings_meta.json` |

旧效果覆盖层的卡密为 14878871、16226786、17484499、21593977、26202165、29762407、40737112、43586926、57728570、61740673、78010363、8131171、82301904、83555666、87910978、95727991。原始资源包保存在工作区根目录，原版 Galatea 的内核二进制可从上游基线提取。

408 发布脚本的摘要和原版卡记录的摘要见 `manifest.json`。基础 CDB 文件 SHA-256 为 `ea0d25eb8ebbaf48275ecec67084de6cce260bea57e8800abebce52ba3d4c61b`。
