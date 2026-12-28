# 良信互联 (Liangxin) for Home Assistant

通过良信互联（Nader）账号在 Home Assistant 里开关窗帘、切换新风高低档、分别控制空调和地暖、操作多路开关，查看温度、阀门和设备在线状态。支持中国大陆手机号，实际可用功能由设备型号和云端返回的数据决定。

[用 AI 安装](#用-ai-安装) · [在 HACS 中打开](https://my.home-assistant.io/redirect/hacs_repository/?owner=CHENXINXIN1229&repository=home-assistant-liangxin&category=integration) · [下载正式版](https://github.com/CHENXINXIN1229/home-assistant-liangxin/releases/latest) · [English setup](#english-setup)

这是社区维护的非官方集成，依赖涂鸦云和良信互联非公开接口。断网时无法控制设备，App 或云端变更可能影响使用。

**从 v0.4.0 起，安装后直接输入良信互联 App 的手机号和密码即可。** 无需申请开发者账号、填写应用参数或创建 JSON 文件。如果账号触发安全验证，请按提示先在官方 App 中处理。

## 用 AI 安装

如果你的 AI 助手已获授权访问 Home Assistant，它可以帮你安装并检查设备。普通聊天助手可以逐步带你操作。**请在自己的 Home Assistant 页面输入登录信息，别把密码发给 AI。**

[用 ChatGPT 打开下面的话术](https://chatgpt.com/?q=%E8%AF%B7%E5%9C%A8%E6%88%91%E6%8E%88%E6%9D%83%E7%9A%84%20Home%20Assistant%20%E4%B8%8A%E5%AE%89%E8%A3%85%E6%88%96%E6%9B%B4%E6%96%B0%E3%80%8C%E8%89%AF%E4%BF%A1%E4%BA%92%E8%81%94%E3%80%8D%E5%B9%B6%E9%AA%8C%E6%94%B6%E3%80%82%0A%E9%A1%B9%E7%9B%AE%20https%3A%2F%2Fgithub.com%2FCHENXINXIN1229%2Fhome-assistant-liangxin%0A%0A%E5%85%88%E7%A1%AE%E8%AE%A4%E7%9B%AE%E6%A0%87%E5%AE%9E%E4%BE%8B%E3%80%81%E6%93%8D%E4%BD%9C%E6%9D%83%E9%99%90%E5%92%8C%E7%8E%B0%E6%9C%89%E7%89%88%E6%9C%AC%E3%80%82%E8%83%BD%E6%89%A7%E8%A1%8C%E7%9A%84%E6%AD%A5%E9%AA%A4%E8%AF%B7%E7%9B%B4%E6%8E%A5%E5%81%9A%EF%BC%8C%0A%E7%BC%BA%E5%B0%91%E6%9D%83%E9%99%90%E6%97%B6%E8%AF%B7%E4%B8%80%E6%AD%A5%E6%AD%A5%E6%8C%87%E5%AF%BC%E6%88%91%E3%80%82%E4%B8%8D%E8%A6%81%E5%9C%A8%E8%81%8A%E5%A4%A9%E4%B8%AD%E7%B4%A2%E5%8F%96%E5%AF%86%E7%A0%81%E3%80%81%E4%BB%A4%E7%89%8C%E6%88%96%E9%AA%8C%E8%AF%81%E7%A0%81%E3%80%82%0A%0A1.%20%E5%8F%98%E6%9B%B4%E5%89%8D%E5%A4%87%E4%BB%BD%EF%BC%8C%E4%BF%9D%E7%95%99%E5%B7%B2%E6%9C%89%E8%B4%A6%E5%8F%B7%E3%80%81%E8%87%AA%E5%8A%A8%E5%8C%96%E5%92%8C%E5%85%B6%E4%BB%96%E9%9B%86%E6%88%90%E3%80%82%0A%20%20%20%E5%B7%B2%E6%98%AF%E6%9C%80%E6%96%B0%E7%89%88%E5%B0%B1%E8%B7%B3%E8%BF%87%E5%AE%89%E8%A3%85%E3%80%82%E5%8D%87%E7%BA%A7%E6%B2%BF%E7%94%A8%E5%8E%9F%E5%AE%89%E8%A3%85%E6%96%B9%E5%BC%8F%E3%80%82%0A2.%20%E9%A6%96%E8%A3%85%E4%BC%98%E5%85%88%E7%94%A8%20HACS%E3%80%82%E6%90%9C%E4%B8%8D%E5%88%B0%E5%B0%B1%E5%B0%86%E4%B8%8A%E9%9D%A2%E7%9A%84%E4%BB%93%E5%BA%93%E6%B7%BB%E5%8A%A0%E4%B8%BA%E3%80%8C%E9%9B%86%E6%88%90%E3%80%8D%EF%BC%8C%0A%20%20%20%E6%A0%B8%E5%AF%B9%E6%9D%A5%E6%BA%90%E5%90%8E%E4%B8%8B%E8%BD%BD%E6%9C%80%E6%96%B0%E6%AD%A3%E5%BC%8F%E7%89%88%E3%80%82%0A%20%20%20%E6%B2%A1%E6%9C%89%20HACS%20%E6%97%B6%EF%BC%8C%E4%BB%8E%E8%AF%A5%E4%BB%93%E5%BA%93%E6%9C%80%E6%96%B0%E6%AD%A3%E5%BC%8F%E7%89%88%E4%B8%8B%E8%BD%BD%20liangxin-manual.zip%EF%BC%8C%0A%20%20%20%E4%BB%85%E5%B0%86%E5%8C%85%E5%86%85%20custom_components%2Fliangxin%20%E6%94%BE%E5%88%B0%E9%85%8D%E7%BD%AE%E7%9B%AE%E5%BD%95%E4%B8%8B%E7%9A%84%E5%90%8C%E5%90%8D%E8%B7%AF%E5%BE%84%E3%80%82%0A%20%20%20%E9%85%8D%E7%BD%AE%E7%9B%AE%E5%BD%95%E5%B0%B1%E6%98%AF%20configuration.yaml%20%E6%89%80%E5%9C%A8%E7%9B%AE%E5%BD%95%E3%80%82%0A3.%20%E5%A6%82%E9%9C%80%E9%87%8D%E5%90%AF%EF%BC%8C%E5%85%88%E5%BE%81%E5%BE%97%E6%88%91%E5%90%8C%E6%84%8F%EF%BC%8C%E5%8F%AA%E9%87%8D%E5%90%AF%20Home%20Assistant%20%E5%B9%B6%E7%AD%89%E5%BE%85%E6%81%A2%E5%A4%8D%E3%80%82%0A%20%20%20%E5%9C%A8%E3%80%8C%E8%AE%BE%E7%BD%AE%20%E2%86%92%20%E8%AE%BE%E5%A4%87%E4%B8%8E%E6%9C%8D%E5%8A%A1%E3%80%8D%E6%9F%A5%E6%89%BE%E8%89%AF%E4%BF%A1%E4%BA%92%E8%81%94%EF%BC%8C%E6%9C%AA%E9%85%8D%E7%BD%AE%E6%89%8D%E7%82%B9%E3%80%8C%E6%B7%BB%E5%8A%A0%E9%9B%86%E6%88%90%E3%80%8D%E3%80%82%0A%20%20%20%E8%AE%A9%E6%88%91%E5%9C%A8%E6%9C%AC%E6%9C%BA%E8%BE%93%E5%85%A5%E6%89%8B%E6%9C%BA%E5%8F%B7%E5%92%8C%E5%AF%86%E7%A0%81%E5%B9%B6%E5%AE%8C%E6%88%90%E9%AA%8C%E8%AF%81%EF%BC%8C%E6%97%A0%E9%9C%80%E5%88%9B%E5%BB%BA%20JSON%20%E6%96%87%E4%BB%B6%E3%80%82%0A4.%20%E7%99%BB%E5%BD%95%E5%90%8E%E7%BB%A7%E7%BB%AD%EF%BC%8C%E5%8F%AA%E8%AF%BB%E6%A0%B8%E5%AF%B9%E7%89%88%E6%9C%AC%E3%80%81%E5%8A%A0%E8%BD%BD%E7%8A%B6%E6%80%81%E3%80%81%E8%AE%BE%E5%A4%87%E5%92%8C%E5%AE%9E%E4%BD%93%E6%95%B0%E9%87%8F%E5%8F%8A%E5%88%B7%E6%96%B0%E6%83%85%E5%86%B5%E3%80%82%0A%20%20%20%E4%B8%8D%E8%A6%81%E5%BC%80%E5%85%B3%E8%AE%BE%E5%A4%87%E6%88%96%E8%B0%83%E6%B8%A9%E3%80%82%E6%8A%A5%E5%91%8A%E5%AE%9E%E6%B5%8B%E7%BB%93%E6%9E%9C%E5%92%8C%E6%9C%AA%E5%AE%8C%E6%88%90%E9%A1%B9%EF%BC%8C%E5%A4%B1%E8%B4%A5%E6%97%B6%E7%BB%99%E5%87%BA%0A%20%20%20%E8%84%B1%E6%95%8F%E9%94%99%E8%AF%AF%E5%92%8C%E6%81%A2%E5%A4%8D%E6%AD%A5%E9%AA%A4%E3%80%82%E4%BB%85%E4%B8%8B%E8%BD%BD%E6%88%90%E5%8A%9F%E4%B8%8D%E7%AE%97%E9%83%A8%E7%BD%B2%E5%AE%8C%E6%88%90%E3%80%82) · [查看纯文本](https://raw.githubusercontent.com/CHENXINXIN1229/home-assistant-liangxin/main/AI-DEPLOY.txt)

使用其他助手时，点代码框右上角的复制按钮，将整段发给它。若 ChatGPT 没有自动带入文字，也可以这样操作。

```text
请在我授权的 Home Assistant 上安装或更新「良信互联」并验收。
项目 https://github.com/CHENXINXIN1229/home-assistant-liangxin

先确认目标实例、操作权限和现有版本。能执行的步骤请直接做，
缺少权限时请一步步指导我。不要在聊天中索取密码、令牌或验证码。

1. 变更前备份，保留已有账号、自动化和其他集成。
   已是最新版就跳过安装。升级沿用原安装方式。
2. 首装优先用 HACS。搜不到就将上面的仓库添加为「集成」，
   核对来源后下载最新正式版。
   没有 HACS 时，从该仓库最新正式版下载 liangxin-manual.zip，
   仅将包内 custom_components/liangxin 放到配置目录下的同名路径。
   配置目录就是 configuration.yaml 所在目录。
3. 如需重启，先征得我同意，只重启 Home Assistant 并等待恢复。
   在「设置 → 设备与服务」查找良信互联，未配置才点「添加集成」。
   让我在本机输入手机号和密码并完成验证，无需创建 JSON 文件。
4. 登录后继续，只读核对版本、加载状态、设备和实体数量及刷新情况。
   不要开关设备或调温。报告实测结果和未完成项，失败时给出
   脱敏错误和恢复步骤。仅下载成功不算部署完成。
```

## 通过 HACS 安装

1. [在 HACS 中打开此集成](https://my.home-assistant.io/redirect/hacs_repository/?owner=CHENXINXIN1229&repository=home-assistant-liangxin&category=integration)。也可在 HACS 右上角菜单打开「自定义存储库」，填写 `https://github.com/CHENXINXIN1229/home-assistant-liangxin`，类别选择「集成」。
2. 搜索「良信互联」或 `Liangxin`，下载集成并完整重启 Home Assistant。
3. 打开[添加良信互联](https://my.home-assistant.io/redirect/config_flow_start/?domain=liangxin)，或者进入「设置 → 设备与服务 → 添加集成」，搜索「良信互联」。输入中国大陆手机号和良信互联密码。登录后集成会自动发现账号下的家庭和设备。

## 手动安装或更新

1. 先备份 Home Assistant 配置。升级时保留已有集成配置，先把旧版 `custom_components/liangxin` 文件夹移到配置目录以外。
2. 从[最新发行版](https://github.com/CHENXINXIN1229/home-assistant-liangxin/releases/latest) 下载 `liangxin-manual.zip`。解压后，把 `custom_components` 文件夹合并到 Home Assistant 配置目录。请保留其他自定义集成。目录内应有 `configuration.yaml` 和 `custom_components/liangxin/manifest.json`。
3. 完整重启 Home Assistant。首次加载会联网安装 `tuya-mobile==1.2.0`。若出现依赖安装失败，请检查 Home Assistant 主机访问 PyPI 的网络和日志。
4. 首次安装进入「设置 → 设备与服务 → 添加集成」，搜索「良信互联」，填写手机号和密码。升级用户无需重复添加账号。
5. 可通过集成的「配置」修改刷新间隔。默认为 60 秒，可设置为 30 至 600 秒。修改后自动重新加载。

在 Home Assistant Core 2026.12.3、Python 3.14.6 的隔离环境中使用模拟云端响应验证。其他版本的兼容性未实测。

## 旧版升级

通过 HACS 更新或手动替换集成文件后重启 Home Assistant。请保留现有集成条目和自动化，通常无需重新填写账号。

- 没有 `liangxin_app.json` 的用户无需新建文件。旧版四个字段均为空字符串的模板也会自动使用内置配置。
- 已有有效自定义配置的用户可以保留文件，集成会优先使用它。若希望改用内置配置，将 `configuration.yaml` 旁的 `liangxin_app.json` 移到配置目录外，然后重新加载集成。
- 若文件不完整、格式有误或无法读取，集成会提示修复或移走文件。集成不会覆盖、删除该文件，也不会在登录失败后轮流尝试不同应用配置。

## 设备与操作

- 同一面板中的地暖和空调按独立功能码建实体。目标温度、开关、模式和风速按产品定义适配。供暖开启表示启用了地暖，不代表阀门一直处于开启状态。阀门状态为独立只读实体。
- 优先使用 App 的通道名。离线时在线传感器显示断开，控制实体不可用，命令不会排队。复电后，收到对应通道的有效状态才恢复控制。在线标记、空值或其他通道的读数都不能单独恢复该通道。
- 合并同一家庭的自有和共享设备，按设备编号去重。未知产品暂时只显示连接状态，后续轮询重新查询功能定义。云端连接或账号认证失败时会明确报错。
- 只读布尔值作为二进制传感器。只提供明确支持的开关，不暴露设备复位、滤芯复位、电机方向和含义不明的面板总开关。未识别产品只显示可确认的状态。
- 云端拒绝或写入没有得到确认时会提示错误。常规设置会回读设备状态。设备返回较慢时先重读再刷新。请先检查设备状态，避免重复操作。部分配置值默认禁用，可在实体管理中启用。暂不提供场景触发。

### 每个房间的空调、地暖和新风分别控制

从 v0.5.1 起，双功能温控面板也会按功能拆分。在「设置 → 设备与服务 → 良信互联 → 设备」里，每个功能都有独立的设备页，可以分别加入仪表盘、指定区域或作为自动化目标。

- 卧室的空调和地暖共用一块面板时，会显示「卧室空调」和「卧室地暖」。调节其中一个的温度或开关时，只向对应功能发送指令。
- 客厅三合一面板继续显示「客厅空调」「客厅地暖」「客厅新风」。单功能温控器保留原设备。
- 名字取自 App，Home Assistant 自定义名称优先。若两套温控共用一个室温探头，当前室温读数可能相同，设定温度仍可独立调整。

| 设备 | 可用功能（按型号显示） |
| --- | --- |
| 空调 | 开关、模式、温度、空调风速、睡眠和空调故障。保留原面板的在线状态等公共信息。 |
| 地暖 | 开关、温度、防冻、阀门状态和地暖故障。 |
| 新风 | 开关、低风速、高风速和新风故障。 |

**升级后请核对按设备执行的自动化。** 更新集成并完整重启 Home Assistant，保留原账号。含空调的面板把原设备 ID 留给空调，原先按整块面板操作地暖或新风的自动化需要改选对应设备。如需同时控制两者，请明确选中两个设备。按实体 ID 控制的自动化通常无需改动。新设备首次创建时会尝试沿用面板所在区域。

### 窗帘与新风（v0.5.0 起）

升级并完整重启后，在「设置 → 设备与服务 → 良信互联 → 设备」打开对应设备。原有开关和只读传感器会保留。若仪表盘仍只显示读数，请把下列新实体添加到卡片。

| 想做什么 | 在 Home Assistant 里操作 |
| --- | --- |
| 打开、停止、关闭窗帘 | 选择窗帘实体（`cover`）。双路面板每路一个，优先显示 App 里的通道名。单独上报的电机也有自己的实体。 |
| 仅切换新风档位 | 在新风设备的「风速」或「新风风速」下拉框（`select`）选择「低风速」或「高风速」。只发送风速设置，不发送开机指令。 |
| 开关新风或开机并调速 | 使用「新风」风扇实体（`fan`）。两档分别显示为 50% 和 100%。设为 0% 会关机，关机时选择非零风速会同时开机。新风调速不改变空调风速。 |

窗帘的「控制指令」和百分比读数可能只记录最后一次操作或目标值。没有可靠位置反馈时，窗帘状态会显示「未知」，仍可用开、停、关三个按钮。云端确认收到命令不能证明电机已到位。若面板和电机实际联动同一幅窗帘，自动化中选用其中一个即可。

自动化可调用 `cover.open_cover`、`cover.stop_cover`、`cover.close_cover`。新风下拉框的 `select.select_option` 使用 `low` 或 `high`。请选中新风实体，避免误选空调。

## 重新认证与隐私

会话明确失效时，集成尝试一次重新登录。凭据失效后，按 Home Assistant 的重新认证提示输入当前密码。遇到短信、安全验证、账号限制时，请在官方 App 处理后重试，集成没有内置验证码流程。App 登录可能与集成互相影响。

Home Assistant 会在配置目录中保存手机号和密码供自动登录，会话保存在运行时内存中。请保护配置目录、备份与管理员账号。发布包仅包含应用级配置。请勿在 Issue、截图或日志中提供个人配置文件、账号、会话、家庭名称、设备标识或原始云端响应。

## 排查问题

| 现象 | 建议操作 |
| --- | --- |
| 仍提示配置应用参数 | 确认已安装 v0.4.0 或以上版本并完整重启。若提示自定义配置无效，请按[旧版升级](#旧版升级)处理。 |
| 登录失败或需要验证 | 确认使用良信互联账号并在官方 App 完成验证后重新认证。请勿连续重复登录。 |
| 能看到设备，但暂时无法控制 | 先核对 App 中的在线状态。复电后等一个刷新周期。未知产品需要云端提供功能定义，空值或离线缓存不会确认控制成功。 |
| 需要反馈问题 | 在集成条目菜单里下载诊断。集成提供的部分只含刷新结果和设备数量统计。完整文件可能包含 Home Assistant 环境信息，请只复制相关计数到 [Issue](https://github.com/CHENXINXIN1229/home-assistant-liangxin/issues/new/choose)。 |

## 本地只读诊断

在项目根目录运行以下命令。请在支持隐藏输入的本机终端里输入手机号、密码。脚本通过涂鸦云验证登录并读取家庭和设备列表，只输出数量，不打印账号、家庭名、设备名、编号或状态值，不发送控制指令。正常运行的集成不依赖此脚本。

```shell
python -m pip install tuya-mobile==1.2.0
python tools/test_login.py
```

默认使用内置配置。如果当前目录有旧版 `liangxin_app.json`，按上述升级规则处理。也可通过 `--profile` 指定一个现有的自定义配置文件。如果有设备在离家时被切断供电，离线计数可能增加。复电时设备可能先恢复网络，稍后才上报状态。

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

This unofficial cloud integration supports Liangxin (Nader) air conditioning, floor heating, curtain controls, two-speed ventilation, switches and sensors in mainland China. The application profile has been included since version 0.4.0. You only need your Liangxin phone number and password for normal setup.

1. [Open the integration in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=CHENXINXIN1229&repository=home-assistant-liangxin&category=integration), download it and restart Home Assistant.
2. Go to Settings → Devices & services → Add integration. Search for Liangxin and sign in with your mainland Chinese mobile number and Liangxin password. If prompted, complete verification in the official app first.
3. Keep your existing entry when upgrading. A valid `liangxin_app.json` still takes precedence. To use the bundled profile, move the override out of the configuration directory and reload the integration. An unfilled template from 0.3.x uses the bundled profile automatically.

From v0.5.1, dual and triple HVAC panels expose separate devices for each supported function. For example, one bedroom panel can provide independent AC and floor heating devices. The original device ID stays with AC when present. After restarting Home Assistant, check device-targeted automations for heating and ventilation. Existing entity IDs are preserved.

For curtains, use the open, stop and close buttons even if the physical position is unknown. The ventilation speed selector changes only the stored low/high setting. Choosing a nonzero speed on the fan entity also turns on ventilation.

Home Assistant stores your credentials locally for session renewal. Protect your configuration and backups.
