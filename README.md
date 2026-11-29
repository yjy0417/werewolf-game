# 网页狼人杀（课程小组作业）

本地联机网页版狼人杀：创建/加入房间、发牌、夜晚行动、白天投票、胜负判定。

## 功能

- 6~9 人局（角色：狼人 / 村民 / 预言家 / 女巫 / 猎人）
- 房间号联机（多开浏览器标签即可自测）
- 夜晚：狼人刀人、预言家查验、女巫解药/毒药
- 白天：公布死亡 → 讨论 → 投票放逐
- 猎人开枪、胜负判定、战报日志

## 运行

```bash
cd werewolf-game
pip install -r requirements.txt
python app.py
```

浏览器打开：<http://127.0.0.1:5000>

### 单人演示

1. 标签页 A：输入昵称 → **创建房间**，记下房间号  
2. 再开 5~8 个标签：不同昵称 + 同一房间号 → **加入**  
3. 回到房主标签 → **开始游戏**

## 技术栈

- 后端：Python + Flask + Flask-SocketIO  
- 前端：HTML / CSS / JavaScript（Socket.IO）

## 目录

```text
werewolf-game/
├── app.py              # Web 服务与实时通信
├── game/
│   ├── engine.py       # 房间与规则引擎
│   └── roles.py        # 角色配置
├── templates/index.html
├── static/
│   ├── app.js
│   └── style.css
└── requirements.txt
```

## 提交说明（课程）

- 仓库放到 GitHub，保留清晰 commit 记录  
- 课件要求 **2 人一组** 且有多人协作提交；若暂时一人开发，请尽早拉队友共同 commit  
- 截止：代码仓库 12 月 7 日前；另需 PPT + 电子报告上传雨课堂  
