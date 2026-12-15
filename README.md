# 围棋

无需注册的 9 路、13 路、19 路围棋对弈。

**在线使用：https://xiaoyamao.github.io/weiqi/**

此仓库仅含公开静态前端；独立 HTTPS 后端运行真实 KataGo v1.18.1 Eigen AVX2，官方 g170-b6c96-s175395328-d26788732 网络（CC0）。不是浏览器模拟棋手。上游：https://github.com/lightvector/KataGo 。

- 中国数子，贴 7.5 目，禁止自杀和全局同形；支持提子、停手、认输和 SGF 导出。
- 两次连续停手终局。请先提净死子：所有盘面棋子算活，不自动判死活。
- CPU 搜索档位上限 2 / 8 / 16 visits，每步约 3 秒时间上限；不宣称段位或专业棋力。
- 匿名共享服务有速率及排队限制。无账户、无 cookie；对局令牌存在本机浏览器，对局闲置两小时或服务重启失效。请及时导出棋谱。
- HTTPS API 固定为独立后端，CORS 仅允许 `https://xiaoyamao.github.io`。

网络许可说明：https://katagotraining.org/network_license/

本前端为独立界面，不代表或隶属 KataGo 官方项目。
