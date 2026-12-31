# Personal Finance Manager manual

Version 1.0.0.0 · [Español](es.md) · [简体中文](zh.md)

This program brings your family's expenses and income together on your own computer. It reads your bank statements, classifies them and shows you where the money goes. The screenshots show an invented family.

## 1. The essentials

- **Your data is yours.** It stays on your computer. Something only leaves it if you turn on the AI (section 6) or Google Drive (section 13).
- **Nothing is saved without you seeing it.** Every import is reviewed before you confirm it, and a backup is made first.
- **Nothing is deleted.** Whatever you no longer need is voided or deactivated, and can be recovered.
- **Nothing is made up.** If the program does not know something, it asks or leaves it as "unclassified".

### The monthly routine

1. Download the statements for your bank accounts and cards, in Excel or CSV.
2. Import them, review the table and confirm (section 4).
3. Classify the new descriptions (section 6).
4. Check whether there are links to confirm (section 8).
5. Look at the dashboard (section 11). The Excel files update themselves.

## 2. Installing

1. Open `PersonalFinanceManager-1.0.0.0-instalador.exe`. It works on 64-bit Windows 10 (1809 or later) and 11. It does not need administrator rights.
2. The installer is not signed, so Windows may warn that it does not recognise the author. If you downloaded it from the project page, click "More info" and "Run anyway".
3. To update, install the new version over the old one. Your data is kept and, if it has to be adapted, a backup is made first.
4. To remove it, use "Apps" in Windows settings. Your data is not deleted.

You can change the language in **Settings**. It takes effect at once.

## 3. First steps

![Home screen](img/en/inicio.png)

**Home** shows what is left to do. Everything starts in **People and accounts**:

1. On the **People** tab, add each member of the family.
2. On **Accounts**, add your accounts. An account with several holders is joint: its expenses are split between them.
3. On **Cards**, add your cards and the account each one is charged to.

![People and accounts](img/en/cuentas.png)

Enter the IBAN of each account: it is used to recognise its statements. It is not stored in full, only a fingerprint and the last 4 digits. For cards, only the last 4 are stored.

If you pay for things in cash, also create an account of type **Cash**.

## 4. Importing statements

Files in xlsx, xls, csv, ods and txt format from any bank will do. PDFs will not: download the statement in Excel or CSV.

1. In **Import**, click **Import statements** and pick one or more files. They can come from several banks and months at once.
2. The first time the program sees a format, it shows how it has understood it:

![Statement format](img/en/formato.png)

Check the account, dates, descriptions and amounts in the sample. If something is wrong, change the column or the format. Some cards list purchases as positive amounts: tick **Purchases are shown as positive: change the sign**. When you click **Save**, the format is remembered and you are not asked again.

3. Review the table:

![Import review](img/en/revision.png)

| Colour | Meaning |
|---|---|
| White | New transaction. It will be imported. |
| Yellow | You have to decide: it may be a duplicate or something is missing. |
| Grey | Already saved. It will not be imported. |

In yellow rows, correct the value in the table itself or choose **Import** or **Do not import**. You can also change the type, category or account of several rows at once.

4. Click **Confirm import**. A backup is made first: restoring it undoes the whole import.

You can import statements that overlap: repeated transactions are recognised. If you close the program halfway, the review is still there when you come back.

If you see a warning that **the balance does not add up**, a transaction may be missing between two rows, or one may have been misread. Compare it with your bank's website.

## 5. Transaction types

The type decides whether something counts as an expense. You can change it in **Transactions**.

| Type | Does it count? | Example |
|---|---|---|
| **Expense** | Yes, as an expense | Groceries |
| **Income** | Yes, as income | Your salary |
| **Refund** | Subtracted from expenses | Returned clothes |
| **Internal transfer** | No | From one of your accounts to another |
| **Card payment** | No | The monthly Visa charge |
| **Savings** | No, shown separately | Transfer to your savings account |
| **Cash withdrawal** | No, shown separately | Taking money out of a cash machine |

**Credit cards** count on the day of each purchase, not on the day the bank charges the total. For that you also have to import the card statement. If you do not, the monthly charge counts as an expense, so that it does not disappear.

**Cash**: taking money out is not spending it. Write down by hand what you pay for with it.

## 6. Classifying

Well-known shops are classified automatically. The rest wait in **To classify**:

![Descriptions to classify](img/en/clasificar.png)

Click **Classify one by one** and choose a category for each description. It is remembered for the next ones. The amount is deliberately not shown: someone else can classify without seeing how much was spent. If you do not know what it is, click **I don't know**.

### Classifying with AI (optional)

It is turned off. It needs an Anthropic account, which is paid for separately according to use.

1. Create a key at [platform.claude.com](https://platform.claude.com).
2. In **Settings**, tick **Ask the AI about anything the rules do not recognise**, paste the key into **API key** and click **Save**.

Only the name of the shop, without numbers, and the list of categories are sent. Never amounts, balances, dates, accounts, cards or statements. Transfers, Bizum payments and salaries are not sent, because they often contain people's names. Even so, a name in another kind of description could get through. When you click **Ask the AI** you see the texts before they are sent; after an import, the query is automatic.

### Categories, rules and merchants

![Categories](img/en/categorias.png)

In **Categories** you can create your own. The rules are in **Rules**; yours take priority over the others and never change what you have classified by hand. **Merchants** groups the different names your bank uses for the same shop.

## 7. Transactions

![Transactions](img/en/movimientos.png)

Search by description and filter by year, account or type. You can select several at once. The date, description and amount that come from the bank cannot be changed; everything else can.

- **Add transaction**: for anything that is not in a statement, such as a cash payment.
- **Split**: says whose expense it is. It can belong to one person, be joint in equal parts or be shared by percentages.
- **Void**: it stops counting, but is kept. Tick **Show voided** and click **Restore** to recover it.

### Payments that cover several months

![A payment spread over several months](img/en/movimiento.png)

For yearly insurance or quarterly rent, edit the transaction, tick **Spread over months** and enter the dates it covers. You can then look at it in two ways:

- **Real expense**: the whole payment, on the day it was made. €240 in November.
- **Normalised expense**: spread over the months it covers. €20 a month for a year.

## 8. Links

![Links to confirm](img/en/vinculos.png)

When you move money from one of your accounts to another, the bank records it twice: it leaves one and enters the other. The program joins both entries so that they do not count as an expense and income. Clear cases are joined automatically. Doubtful ones wait in **Links**: choose **It is the same operation** or **It is not**. Until you decide, they count as an expense and income.

## 9. Payments

![Payment calendar](img/en/calendario.png)

The **Calendar** tab shows what has to be paid in the next 30, 60 or 90 days, and what is overdue. An expected payment does not count as an expense until it is paid.

![Recurring expenses](img/en/recurrentes.png)

**Recurring** holds the ones that repeat: subscriptions, rent, insurance. Click **Find in my transactions** and the program suggests those it already sees repeated. When you import the real charge, it is joined to the expected one. If you paid it another way, use **Already paid**.

![Adding a recurring expense](img/en/recurrente.png)

## 10. Budgets

![Budgets](img/en/presupuestos.png)

Click **Add budget** and choose what to limit (everything or one category), whose it is, whether it is monthly or annual, and how much. You are warned at 70, 90 and 100 %, or at the percentages you type. A category includes its subcategories. If you change it, past months keep the one they had.

![Adding a budget](img/en/presupuesto.png)

## 11. Dashboard

![Dashboard](img/en/panel.png)

The figures for the month and the year are at the top; the charts are below. Comparisons always use the same months, so an unfinished year does not look cheaper. A month without data is left blank: that is not the same as spending nothing.

- The filters at the top change the month, year, person, category and kind of expense (real or normalised).
- Click a month to select it, or a category to see what is inside.
- Move the mouse over a chart to see its figures. **Show table** shows them in a table.

![More charts](img/en/panel-detalle.png)

![A single category](img/en/panel-categoria.png)

Expenses by person add up each person's own expenses and their share of joint and shared ones.

## 12. Analysis and Excel reports

![Year summary](img/en/analisis.png)

**Analysis** holds the tables: the summary of each year, the comparison between two years, one category year by year, and merchants. If a year has missing months, you are told, and only the months with data in both years are compared.

![Comparing two years](img/en/comparar.png)

**Excel reports** has three files with the same data, one per language: `Finanzas_ES.xlsx`, `Finances_EN.xlsx` and `Finances_ZH.xlsx`.

![Excel reports](img/en/informes.png)

They are rebuilt when you confirm an import, or with **Update now**. They include all the history, with one sheet of transactions per year.

![Charts in the Excel file](img/en/excel.png)

- **Do not type in them**: anything you add is lost at the next update. If you want to write notes, make a copy with another name.
- If one is open in Excel, it cannot be updated. Close it and try again.
- The 10 previous sets are kept in the `Anteriores` subfolder.

## 13. Google Drive (optional)

![Google Drive](img/en/drive.png)

It uploads the three Excel files to a folder in your Drive, so that you can see them on your phone or share them. The database and the bank statements are never uploaded.

Google requires credentials of your own. You create them just once, for free (menu names may change):

1. Go to [console.cloud.google.com](https://console.cloud.google.com) with your account and create a project.
2. Search for "Google Drive API" and click "Enable".
3. Open "Google Auth platform" and click "Get started". Enter a name and your email, and choose "External" as the audience.
4. In "Audience", click "Publish app". If you leave it as "Testing", the permission expires every 7 days.
5. In "Clients", click "Create client", choose "Desktop app" and download the JSON file.
6. In the program, click **Load credentials** and pick that file. Then click **Connect account**.
7. In the browser, choose your account and accept. Google may warn that it has not verified the app: it is the one you have just created. Open the advanced options to continue.
8. Back in the program, click **Upload now**. Tick **Upload them every time the reports are updated** if you want them to be uploaded automatically.

With **Share**, another person can see the folder but not change anything. To stop sharing it, do so from Drive.

If someone changes a report in Drive, the program does not replace it without asking you.

## 14. Backups

![Backups](img/en/copias.png)

A backup is made once a day, and another before each import, update or restore. They are on the same disk, so from time to time click **Save a copy to** and save one to an external drive. **Backups are not encrypted**: keep them somewhere safe.

- **Undoing an import**: choose the backup with the reason **Before an import** and click **Restore selected**. Anything you did afterwards is lost.
- **Moving to another computer**: save a backup, install the program on the new computer and click **Restore from file**. The AI and Google keys are not in the backup: you have to enter them again.
- If the data is damaged, the program offers to restore the latest backup when it starts, and keeps the damaged file.

## 15. Settings

![Settings](img/en/configuracion.png)

The **Main currency** is the one used in reports. If you have accounts in other currencies, add the exchange rates in **Exchange rates**. Until then, those transactions are not included, and you are told so.

![Exchange rates](img/en/cambios.png)

Your data is in `%LOCALAPPDATA%\PersonalFinanceManager`. **The database is not encrypted**: it is protected by your Windows password. If you share the computer, use a separate Windows account for each person.

## 16. If something goes wrong

| What happens | What to do |
|---|---|
| A statement cannot be read | Download it again in Excel or CSV. If it has a password, remove it in Excel. |
| Dates are swapped | In the format window, change **Date format**. |
| Expenses look doubled | Check **Links**: there may be a transfer or a card payment to confirm. |
| Card expenses are missing | Import the card statement too. |
| An expense is in the wrong category | In **Transactions**, select it and click **Change category**. |
| A year looks cheaper | It may have missing months. Compare it in **Compare years**. |
| The Excel files do not update | Close the files if they are open. |
| Google asks for permission every week | Step 4 of section 13 is missing. |
| It says it is already open | Look for it on the taskbar. If it is not there, restart the computer. |
| Unexpected error | The details are in the `logs` folder, inside the data folder. |

## 17. What it does not do

- It does not connect to your banks or move money.
- It does not read PDFs.
- It does not work on two computers at once with the same data.
- It does not replace a tax adviser: the reports are not a tax return.
