# Personal Finance Manager 使用手册

版本 1.0.0.0 · [Español](es.html) · [English](en.html)

本程序把全家的支出和收入集中在您自己的电脑上。它读取银行对账单，进行分类，并告诉您钱花在了哪里。手册中的截图使用的是虚构的家庭。

## 1. 基本原则

- **数据归您所有。** 数据保存在您的电脑上。只有启用 AI（第 6 节）或 Google Drive（第 13 节）时，才会有内容传出。
- **未经您查看，不会保存任何内容。** 每次导入都需要先核对再确认，并且会先进行备份。
- **不会删除任何内容。** 不再需要的内容只会作废或停用，可以恢复。
- **不会编造任何内容。** 程序不知道的，会询问您，或标记为“未分类”。

### 每月流程

1. 下载银行账户和银行卡的对账单，格式为 Excel 或 CSV。
2. 导入文件，核对表格并确认（第 4 节）。
3. 为新的说明分类（第 6 节）。
4. 查看是否有待确认的关联（第 8 节）。
5. 查看仪表板（第 11 节）。Excel 文件会自动更新。

## 2. 安装

1. 打开 `PersonalFinanceManager-1.0.0.0-instalador.exe`。适用于 64 位 Windows 10（1809 或更高版本）和 Windows 11，不需要管理员权限。
2. 安装程序没有数字签名，因此 Windows 可能提示无法识别发布者。如果是从项目页面下载的，请点击“更多信息”，然后点击“仍要运行”。
3. 更新时，直接安装新版本即可。数据会保留；如需调整数据格式，会先进行备份。
4. 卸载时，请使用 Windows 设置中的“应用”。您的数据不会被删除。

可以在 [[nav.settings]] 中更改语言，立即生效。

## 3. 开始使用

![首页](img/zh/inicio.png)

[[nav.home]] 会显示尚未完成的步骤。请从 [[nav.accounts]] 开始：

1. 在 [[accounts.tab_people]] 选项卡中添加每位家庭成员。
2. 在 [[accounts.tab_accounts]] 中添加账户。有多位持有人的账户是共同账户，其支出由持有人分摊。
3. 在 [[accounts.tab_cards]] 中添加银行卡及其扣款账户。

![成员与账户](img/zh/cuentas.png)

请填写每个账户的 IBAN，用于识别对账单。程序不会保存完整号码，只保存指纹和最后 4 位数字。银行卡也只保存最后 4 位。

如果您使用现金付款，请再创建一个类型为 [[account_type.cash]] 的账户。

## 4. 导入对账单

支持任何银行的 xlsx、xls、csv、ods 和 txt 文件。不支持 PDF：请下载 Excel 或 CSV 格式的对账单。

1. 在 [[nav.import]] 中点击 [[import.choose]]，选择一个或多个文件。可以同时选择多家银行、多个月份的文件。
2. 首次遇到某种格式时，程序会显示它的识别结果：

![对账单格式](img/zh/formato.png)

请在示例中核对账户、日期、说明和金额。如果有误，请更改对应的列或格式。有些银行卡的消费显示为正数，请勾选 [[setup.invert]]。点击 [[common.save]] 后，程序会记住该格式，以后不再询问。

3. 核对表格：

![核对导入内容](img/zh/revision.png)

| 颜色 | 含义 |
|---|---|
| 白色 | 新交易，将会导入。 |
| 黄色 | 需要您决定：可能重复，或缺少数据。 |
| 灰色 | 已经保存，不会导入。 |

对于黄色的行，请直接在表格中更正，或选择 [[review.import]] 或 [[review.skip]]。也可以同时更改多行的类型、类别或账户。

4. 点击 [[review.confirm]]。确认前会先进行备份：恢复该备份即可撤销整次导入。

可以导入时间重叠的对账单，程序会识别重复的交易。如果中途关闭程序，再次打开时核对内容仍然保留。

如果提示**余额不一致**，可能是两行之间缺少一笔交易，或某一行读取有误。请与银行网站进行比对。

## 5. 交易类型

类型决定一笔交易是否计为支出。可以在 [[nav.movements]] 中更改。

| 类型 | 是否计入 | 示例 |
|---|---|---|
| [[transaction_type.expense]] | 是，计为支出 | 买菜 |
| [[transaction_type.income]] | 是，计为收入 | 工资 |
| [[transaction_type.refund]] | 从支出中扣除 | 退回衣服 |
| [[transaction_type.transfer]] | 否 | 在自己的账户之间转账 |
| [[transaction_type.card_payment]] | 否 | Visa 卡的每月扣款 |
| [[transaction_type.savings]] | 否，单独显示 | 转入储蓄账户 |
| [[transaction_type.cash_withdrawal]] | 否，单独显示 | 从取款机取钱 |

**信用卡**按每次消费的日期计算，而不是银行扣除总额的日期。为此，还需要导入信用卡对账单。如果没有导入，每月扣款会计为支出，以免遗漏。

**现金**：取钱不等于花钱。用现金支付的款项，请手动记录。

## 6. 分类

常见商家会自动分类。其余的在 [[nav.classify]] 中等待处理：

![待分类的说明](img/zh/clasificar.png)

点击 [[classify.ask]]，为每个说明选择类别。程序会记住您的选择。这里特意不显示金额：其他人可以帮忙分类，而不会看到花了多少钱。如果不知道是什么，请点击 [[classify.unknown]]。

### 使用 AI 分类（可选）

此功能默认关闭。需要 Anthropic 账户，按使用量另行付费。

1. 在 [platform.claude.com](https://platform.claude.com) 创建密钥。
2. 在 [[nav.settings]] 中勾选 [[settings.ai_enable]]，将密钥粘贴到 [[settings.ai_key]]，然后点击 [[common.save]]。

只会发送去除数字的商家名称和类别列表，绝不发送金额、余额、日期、账户、银行卡或对账单。转账、Bizum 和工资通常包含人名，因此不会发送。即便如此，其他类型说明中的人名仍有可能被发送。点击 [[classify.ai]] 时，您可以在发送前看到内容；导入后则会自动查询。

### 类别、规则和商家

![类别](img/zh/categorias.png)

在 [[nav.categories]] 中可以创建自己的类别。[[categories.tab_rules]] 中是分类规则：您自己的规则优先，并且不会更改您手动分类的内容。[[categories.tab_merchants]] 将银行对同一商家使用的不同名称归在一起。

## 7. 交易记录

![交易记录](img/zh/movimientos.png)

可以按说明搜索，并按年份、账户或类型筛选，也可以同时选择多笔交易。来自银行的日期、说明和金额不能更改，其他内容可以更改。

- [[movements.add]]：用于对账单中没有的交易，例如现金付款。
- [[movements.set_owner]]：指定这笔支出属于谁。可以属于一个人、平均分摊，或按百分比分摊。
- [[movements.void]]：不再计入，但会保留。勾选 [[movements.show_voided]] 并点击 [[movements.unvoid]] 即可恢复。

### 覆盖多个月份的付款

![分摊到多个月份的付款](img/zh/movimiento.png)

对于年付保险或季付房租，请编辑该交易，勾选 [[movement.period]] 并填写覆盖的日期。这样就有两种查看方式：

- **实际支出**：在付款当天计入全部金额。11 月为 240 欧元。
- **均摊支出**：分摊到所覆盖的月份。一年中每月 20 欧元。

## 8. 关联

![待确认的关联](img/zh/vinculos.png)

在自己的账户之间转账时，银行会记录两次：一次转出，一次转入。程序会将两条记录关联起来，避免计为支出和收入。明确的会自动关联，不确定的在 [[nav.links]] 中等待处理：请选择 [[links.confirm]] 或 [[links.reject]]。在您决定之前，它们会计为支出和收入。

## 9. 付款

![付款日历](img/zh/calendario.png)

[[payments.tab_calendar]] 选项卡显示未来 30、60 或 90 天需要支付的款项，以及已逾期的款项。预计付款在实际支付之前不计为支出。

![定期支出](img/zh/recurrentes.png)

[[payments.tab_recurring]] 中记录重复的付款：订阅、房租、保险等。点击 [[recurring.find]]，程序会推荐它发现的重复付款。导入实际扣款时，会与预计付款关联。如果您用其他方式支付，请使用 [[calendar.pay]]。

![添加定期支出](img/zh/recurrente.png)

## 10. 预算

![预算](img/zh/presupuestos.png)

点击 [[budgets.add]]，选择限制的内容（全部或某个类别）、所属人员、按月或按年，以及金额。达到 70%、90% 和 100%，或您填写的百分比时，程序会提醒。类别包含其子类别。更改预算后，过去的月份仍保留原来的预算。

![添加预算](img/zh/presupuesto.png)

## 11. 仪表板

![仪表板](img/zh/panel.png)

上方是本月和本年的数据，下方是图表。比较时始终使用相同的月份，因此未结束的年份不会显得支出更少。没有数据的月份留空，这与支出为零不同。

- 上方的筛选条件可以更改月份、年份、人员、类别和支出类型（实际或均摊）。
- 点击月份进行选择，点击类别查看其中的内容。
- 将鼠标移到图表上可以查看数值。[[dashboard.show_table]] 会以表格形式显示。

![更多图表](img/zh/panel-detalle.png)

![单个类别](img/zh/panel-categoria.png)

个人支出包括每人自己的支出，以及其在共同和分摊支出中的份额。

## 12. 分析和 Excel 报表

![年度汇总](img/zh/analisis.png)

[[nav.analysis]] 中是各种表格：每年的汇总、两年对比、单个类别的历年数据以及商家。如果某一年缺少月份，程序会提示，并且只比较两年都有数据的月份。

![两年对比](img/zh/comparar.png)

[[nav.reports]] 中有三个数据相同的文件，每种语言一个：`Finanzas_ES.xlsx`、`Finances_EN.xlsx` 和 `Finances_ZH.xlsx`。

![Excel 报表](img/zh/informes.png)

确认导入时会重新生成，也可以点击 [[reports.update]]。报表包含全部历史，每年的交易单独一个工作表。

![Excel 中的图表](img/zh/excel.png)

- **请勿在其中输入内容**：下次更新时会丢失。如需做笔记，请另存一份并使用其他名称。
- 如果文件在 Excel 中打开，则无法更新。请关闭后重试。
- 之前的 10 组文件保存在 `Anteriores` 子文件夹中。

## 13. Google Drive（可选）

![Google Drive](img/zh/drive.png)

将三个 Excel 文件上传到您云端硬盘的文件夹，便于在手机上查看或共享。数据库和银行对账单绝不会上传。

Google 要求使用您自己的凭据。只需创建一次，免费（菜单名称可能会变化）：

1. 使用您的账户登录 [console.cloud.google.com](https://console.cloud.google.com)，创建一个项目。
2. 搜索“Google Drive API”并点击“Enable”启用。
3. 打开“Google Auth platform”，点击“Get started”。填写名称和邮箱，受众选择“External”。
4. 在“Audience”中点击“Publish app”。如果保持“Testing”状态，授权每 7 天过期一次。
5. 在“Clients”中点击“Create client”，选择“Desktop app”，然后下载 JSON 文件。
6. 在程序中点击 [[drive.load_client]] 并选择该文件，然后点击 [[drive.connect]]。
7. 在浏览器中选择账户并同意。Google 可能提示该应用未经验证：这正是您刚刚创建的应用。请打开高级选项继续。
8. 回到程序，点击 [[drive.sync]]。如需自动上传，请勾选 [[drive.auto]]。

使用 [[drive.share]]，其他人可以查看文件夹，但不能修改。如需停止共享，请在云端硬盘中操作。

如果有人在云端硬盘中修改了报表，程序不会在未询问您的情况下替换。

## 14. 备份

![备份](img/zh/copias.png)

每天自动备份一次，每次导入、更新或恢复之前也会备份。备份保存在同一硬盘上，因此请不时点击 [[backups.export]]，将一份保存到外部硬盘。**备份没有加密**：请妥善保管。

- **撤销导入**：选择原因为 [[backup_reason.import]] 的备份，然后点击 [[backups.restore]]。之后所做的更改会丢失。
- **更换电脑**：保存一份备份，在新电脑上安装程序，然后点击 [[backups.restore_file]]。AI 和 Google 的密钥不包含在备份中，需要重新输入。
- 如果数据损坏，程序启动时会提示恢复最近的备份，并保留损坏的文件。

## 15. 设置

![设置](img/zh/configuracion.png)

[[settings.currency]] 用于报表。如果您有其他货币的账户，请在 [[settings.rates]] 中添加汇率。在此之前，这些交易不会计入，程序会给出提示。

![汇率](img/zh/cambios.png)

您的数据位于 `%LOCALAPPDATA%\PersonalFinanceManager`。**数据库没有加密**：由您的 Windows 密码保护。如果多人共用电脑，请为每个人使用单独的 Windows 账户。

## 16. 遇到问题时

| 现象 | 解决方法 |
|---|---|
| 无法读取对账单 | 重新下载 Excel 或 CSV 文件。如有密码，请在 Excel 中取消。 |
| 日期顺序错误 | 在格式窗口中更改 [[setup.date_order]]。 |
| 支出似乎重复计算 | 查看 [[nav.links]]：可能有待确认的转账或信用卡还款。 |
| 缺少银行卡支出 | 请同时导入银行卡对账单。 |
| 支出的类别有误 | 在 [[nav.movements]] 中选中该交易，点击 [[movements.set_category]]。 |
| 某一年的支出显得较少 | 可能缺少月份。请在 [[analysis.tab_compare]] 中比较。 |
| Excel 文件没有更新 | 如果文件已打开，请先关闭。 |
| Google 每周都要求授权 | 缺少第 13 节的第 4 步。 |
| 提示程序已打开 | 请在任务栏中查找。如果没有，请重新启动电脑。 |
| 意外错误 | 详细信息在数据文件夹中的 `logs` 文件夹里。 |

## 17. 程序不具备的功能

- 不连接银行，也不转移资金。
- 不读取 PDF。
- 不能在两台电脑上同时使用同一份数据。
- 不能代替税务顾问：报表不是纳税申报表。
