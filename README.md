# 良信互联 (Liangxin) for Home Assistant

通过良信互联（Nader）账号在 Home Assistant 里分别控制空调和地暖，操作多路开关，查看温度、阀门和设备在线状态。支持中国大陆手机号，实际可用功能由设备型号和云端返回的数据决定。

[在 HACS 中打开](https://my.home-assistant.io/redirect/hacs_repository/?owner=CHENXINXIN1229&repository=home-assistant-liangxin&category=integration) · [下载正式版](https://github.com/CHENXINXIN1229/home-assistant-liangxin/releases/latest) · [English setup](#english-setup)

这是社区维护的非官方集成，依赖涂鸦云和良信互联非公开接口。断网时无法控制设备，App 或云端变更可能影响使用。

> [!IMPORTANT]
> 从 0.3.0 起，首次安装和旧版升级都需要单独的 `liangxin_app.json`。**仅有手机号和密码无法完成登录。** 源码和安装包仅提供空模板。请先确认你有权使用对应的应用参数，再安装或替换旧版。已有有效配置文件的用户请保留原文件。

## 准备本地应用配置

1. 将[空白配置模板](https://raw.githubusercontent.com/CHENXINXIN1229/home-assistant-liangxin/main/liangxin_app.example.json) 保存到 Home Assistant 的 `configuration.yaml` 所在目录，命名为 `liangxin_app.json`。不要放进 `custom_components` 或可通过网页访问的 `www` 目录。
2. 使用获授权的良信互联 Android 1.4.1 应用配置填写四个字符串字段。请保留字段名，不要在此文件中填写手机号、账号密码、会话或自定义服务器地址。
3. 仅允许 Home Assistant 和必要的管理员读取此文件。将它纳入受保护的备份。缺少文件或格式错误时不会尝试登录。修正后重新加载集成，已添加的配置也会自动重试。

| 字段 | 所需格式 |
| --- | --- |
| `app_id` | 20 位字母或数字 |
| `app_secret` | 32 位字母或数字 |
| `cert_sha256_hex` | 64 位十六进制证书指纹，不含分隔符 |
| `app_key` | 32 位字母或数字 |

## 通过 HACS 安装

1. [在 HACS 中打开此集成](https://my.home-assistant.io/redirect/hacs_repository/?owner=CHENXINXIN1229&repository=home-assistant-liangxin&category=integration)。也可在 HACS 右上角菜单打开「自定义存储库」，填写 `https://github.com/CHENXINXIN1229/home-assistant-liangxin`，类别选择「集成」。
2. 搜索「良信互联」或 `Liangxin`，下载集成并完整重启 Home Assistant。HACS 不会安装个人配置文件。
3. 打开[添加良信互联](https://my.home-assistant.io/redirect/config_flow_start/?domain=liangxin)，或者进入「设置 → 设备与服务 → 添加集成」，搜索「良信互联」。如看到应用配置提示，按上文补齐文件后点下一步重新检查。检查通过后再输入手机号和密码。

## 手动安装或更新

1. 先备份 Home Assistant 配置。升级时保留已有集成配置，先把旧版 `custom_components/liangxin` 文件夹移到配置目录以外。
2. 从[最新发行版](https://github.com/CHENXINXIN1229/home-assistant-liangxin/releases/latest) 下载 `liangxin-manual.zip`。解压后，把 `custom_components` 文件夹合并到 Home Assistant 配置目录。请保留其他自定义集成。目录内应有 `configuration.yaml` 和 `custom_components/liangxin/manifest.json`。
3. 完整重启 Home Assistant。首次加载会联网安装 `tuya-mobile==1.2.0`。若出现依赖安装失败，请检查 Home Assistant 主机访问 PyPI 的网络和日志。
4. 首次安装进入「设置 → 设备与服务 → 添加集成」，搜索「良信互联」，填写手机号和密码。升级用户无需重复添加账号。
5. 可通过集成的「配置」修改刷新间隔。默认为 60 秒，可设置为 30 至 600 秒。修改后自动重新加载。

在 Home Assistant Core 2026.12.3、Python 3.14.6 的隔离环境中使用模拟云端响应验证。其他版本的兼容性未实测。

## 设备与操作

- 同一面板中的地暖和空调按独立功能码建实体。目标温度、开关、模式和风速按产品定义适配。供暖开启表示启用了地暖，不代表阀门一直处于开启状态。阀门状态为独立只读实体。
- 优先使用 App 的通道名。离线时在线传感器显示断开，控制实体不可用，命令不会排队。复电后，收到对应通道的有效状态才恢复控制。在线标记、空值或其他通道的读数都不能单独恢复该通道。
- 合并同一家庭的自有和共享设备，按设备编号去重。未知产品暂时只显示连接状态，后续轮询重新查询功能定义。云端连接或账号认证失败时会明确报错。
- 只读布尔值作为二进制传感器。只提供明确支持的开关，不暴露设备复位、滤芯复位、电机方向和含义不明的面板总开关。未识别产品只显示可确认的状态。
- 窗帘控制码和百分比为云端上报值，不能证明物理位置。本版不提供窗帘开合控制、场景触发和新风风速设置。部分配置值默认禁用，可在实体管理中启用。
- 云端拒绝或写入没有得到确认时会提示错误。回读结果中出现其他设备的编号时，不用该结果确认指令。设备返回较慢时先重读再刷新。请先检查设备状态，避免连续重复操作。

## 重新认证与隐私

会话明确失效时，集成尝试一次重新登录。凭据失效后，按 Home Assistant 的重新认证提示输入当前密码。遇到短信、安全验证、账号限制时，请在官方 App 处理后重试，集成没有内置验证码流程。App 登录可能与集成互相影响。

Home Assistant 会在配置目录中保存手机号和密码供自动登录，会话保存在运行时内存中。请保护配置目录、备份与管理员账号。不要在 Issue、截图、日志或提交中包含应用参数、账号、会话、家庭名称、设备标识或原始云端响应。

## 排查问题

| 现象 | 建议操作 |
| --- | --- |
| 配置时一直要求准备应用参数 | 检查文件名是否多了 `.txt`，文件是否与 `configuration.yaml` 同级，四个字段的长度和格式是否正确。通过本地检查仅表示格式有效。 |
| 登录失败或需要验证 | 确认应用参数对应正确版本，在官方 App 完成验证后重新认证。请勿连续重复登录。 |
| 能看到设备，但暂时无法控制 | 先核对 App 中的在线状态。复电后等一个刷新周期。未知产品需要云端提供功能定义，空值或离线缓存不会确认控制成功。 |
| 需要反馈问题 | 在集成条目菜单里下载诊断。集成提供的部分只含刷新结果和设备数量统计。完整文件可能包含 Home Assistant 环境信息，请只复制相关计数到 [Issue](https://github.com/CHENXINXIN1229/home-assistant-liangxin/issues/new/choose)。 |

## 本地只读诊断

在项目根目录运行以下命令。请在支持隐藏输入的本机终端里输入手机号、密码。脚本通过涂鸦云验证登录并读取家庭和设备列表，只输出数量，不打印账号、家庭名、设备名、编号或状态值，不发送控制指令。正常运行的集成不依赖此脚本。

```shell
python -m pip install tuya-mobile==1.2.0
python tools/test_login.py --profile /path/to/liangxin_app.json
```

将示例路径改为实际文件路径。忽略 `--profile` 时使用当前工作目录下的 `liangxin_app.json`。如果有设备在离家时被切断供电，离线计数可能增加。复电时设备可能先恢复网络，稍后才上报状态。

## 开发验证

在 Python 3.14 虚拟环境中执行以下命令。测试使用模拟凭据，不会访问家庭或操作设备。未安装 Home Assistant 时，平台测试会被跳过。

```shell
python -m pip install -r requirements-test.txt
python -m pytest -q tests
ruff check custom_components tests tools
ruff format --check custom_components tests tools
```

参考 [国家电网集成的重新认证实现](https://github.com/stevenjoezhang/hass-state-grid/blob/main/custom_components/state_grid/config_flow.py) 和 [Home Assistant 动态设备发现说明](https://contributors.home-assistant.io/core/quality-scale/dynamic-devices/)。设备功能定义以良信云端产品数据为准。

## English setup

This unofficial cloud integration supports Liangxin (Nader) thermostats, air conditioning, floor heating, switches and sensors in mainland China. It needs an internet connection, a mainland Chinese phone number, a Liangxin account and **four authorized application parameters for the Android 1.4.1 app**. The repository supplies a blank template only.

1. Save the [template](https://raw.githubusercontent.com/CHENXINXIN1229/home-assistant-liangxin/main/liangxin_app.example.json) as `liangxin_app.json` next to `configuration.yaml`. Fill in all four fields and restrict access to the file. Never share this file, even for support.
2. [Open the integration in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=CHENXINXIN1229&repository=home-assistant-liangxin&category=integration), download it and restart Home Assistant.
3. Go to Settings → Devices & services → Add integration. Search for Liangxin and sign in. Home Assistant stores the login for session renewal. If prompted, complete verification in the official app first.
