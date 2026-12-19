# Smart Living Utility (`dsl_sl_utility`) — User Manual & Administrator Guide

**Module Name:** `dsl_sl_utility`  
**Compatibility:** Odoo 18.0 (Community & Enterprise)  
**Target Environment:** Student Halls, Residential Campuses & Facility Management  
**Key Features:** Automated 20% Bill Saving $\rightarrow$ 5% Salary Bonus, Baseline Budgeting, Attachment Proof, and Level-Wise Auto Breakdown  

---

## 1. Executive Summary & Concept

The **`dsl_sl_utility`** module is built for simplicity, transparency, and operational efficiency:
1. **Saving Incentive Configuration**: Admin establishes the institutional saving policy (e.g. **20% bill saving awards a 5% monthly salary bonus**), sets a monthly **Base Amount** (e.g. **৳ 250,000** average monthly baseline), and assigns the building(s) governed by that rule.
2. **Monthly Bill Processing**: At the end of each month, the administrator records the utility bill by simply selecting:
   - **Building** (e.g. *Daffodil Hall*)
   - **Month** (e.g. *September*)
   - **Bill This Month** (e.g. *৳ 200,000*)
   - **Bill Copy** (Photo or scanned attachment of the physical bill)
3. **Automated Calculations**:
   - **Previous Bill**: Automatically loads last month's bill for that building (or uses the policy **Base Amount** of ৳ 250,000 if it is the first month).
   - **Hall Responsible**: Automatically populated from the building's assigned hall officers.
   - **Savings & Salary Bonus**: Computes Saved Amount (৳) and Saving (%). If saving is $\ge 20\%$, a green trophy banner activates, awarding a **5% monthly salary bonus** to the responsible officer.
   - **Level Wise Breakdown**: Automatically divides the bill across all levels of that building (e.g. if the building has 5 levels and the bill is ৳ 250,000, each level automatically receives **৳ 50,000**).
4. **Smart & Trendy Executive Dashboard**:
   - High-impact KPI cards (Total Spend, Monthly Average, Savings Achieved, Bonus Qualified Count).
   - **Smart Month-to-Month Comparator Engine**: Interactively select any two billing months to compare side-by-side cost differences, percentage changes, 20% bonus threshold, and floor-by-floor breakdown.
   - **Data Visualizations**: Monthly spend & savings trend combo chart, building cost share doughnut, and bonus status distribution pie.
   - **Saving Champions Leaderboard**: Performance rankings of Hall Responsibles.


---

## 2. Configuration: Saving Incentive Policies

### 2.1 Setting Up a Saving Incentive Rule
Navigate to: **Utility > Configuration > Saving Incentive**

1. Click **New** (or Create).
2. Configure the policy parameters:
   - **Policy Name**: e.g., `Standard 20% Bill Saving = 5% Salary Bonus`.
   - **Bill Saving Target (%)**: Enter `20.0%` (percentage reduction required to qualify for bonus).
   - **Salary Bonus (%)**: Enter `5.0%` (bonus awarded to staff upon meeting the target).
   - **Base Monthly Amount (৳)**: Enter the baseline average bill (e.g., `250,000.00`).  
     *(This amount serves as the initial comparison baseline before historical bills are recorded).*
   - **Assigned Buildings**: Select which building(s) follow this rule (e.g., *Daffodil Hall*).
   - **Active**: Ensure the toggle is checked.
3. Click **Save**.

---

## 3. Daily / Monthly Operation: Recording Monthly Bills

### 3.1 Creating a Monthly Bill Record
Navigate to: **Utility > Monthly Bill**

1. Click **New** (or Create).
2. Under **Building & Period** (Left Group):
   - **Building**: Select the building from the dropdown (e.g., *Daffodil Hall*).
     - *As soon as you select the building, the system automatically:*
       - Auto-assigns the **Hall Responsible** officer.
       - Links the building's **Saving Incentive** policy.
       - Retrieves the **Previous Bill (৳)** (last month's bill or the policy Base Amount of ৳ 250,000).
       - Automatically generates all floor lines under the **Level Wise** tab!
   - **Billing Month**: Select the month from the dropdown (e.g., *September*).
   - **Billing Year**: Current year (e.g., *2026*).
   - **Bill Date**: Issue date of the utility bill.
3. Under **Bill Information & Copy** (Right Group):
   - **Vendor / Utility Provider**: Select the issuing authority or vendor (e.g., *DESCO*, *DPDC*, *WASA*).
   - **Bill This Month (৳)**: Enter the total bill amount (e.g., `25000.00`).
   - **Previous Bill (৳)**: Readonly field displaying the previous month's bill (or ৳ 250,000 base).
   - **Bill Copy (Attachment)**: Upload the photo or scanned PDF copy of the official utility bill.

---

## 4. Automated Level-Wise Breakdown

Click the **Level Wise** tab on the form:
- If the building has **5 levels** and the total bill is **৳ 250,000**:
  - The system automatically creates 5 lines.
  - Each level line is allocated an equal share:
    $$\text{Level Bill Amount} = \frac{৳ 250,000}{5} = ৳ 50,000$$
- If the total bill is entered as **৳ 200,000**:
  - Each level automatically updates to **৳ 40,000** ($৳ 200,000 \div 5$).
- Each line displays:
  - **Level / Floor**: Name of the floor (e.g., *Level 1*, *Level 2*).
  - **Level Responsible**: Automatically mapped from the floor's assigned **Utility Responsible Users** (`utility_responsible_user_ids` on the Level model), displaying assigned officers with tags.
  - **Level Bill (৳)**: The floor's calculated share.
  - **Previous Level Bill (৳)**: The previous month's floor share.
  - **Saving Amount (৳) & Saving (%)**: Month-over-month reduction for that floor.
  - **Bonus Status**: Green badge (`Eligible (+5% Bonus)`) when savings target is met.

> [!TIP]
> **Configuring Level Responsible Users**: You can assign utility officers to each level under **Facilities > Levels** using the **Utility Responsible Users** field. When a monthly bill is created for a building, these users are automatically pulled into the Level Wise breakdown!

---

## 5. Instant Savings & Bonus Calculation

The system evaluates the savings automatically:

$$\text{Saving Amount (৳)} = \text{Previous Bill} - \text{Bill This Month}$$

$$\text{Saving (\%)} = \left(\frac{\text{Saving Amount}}{\text{Previous Bill}}\right) \times 100$$

### Example Scenarios:

| Scenario | Previous Bill | Current Bill | Saved (৳) | Saving (%) | Result / Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **20% Savings Achieved** | ৳ 250,000 | ৳ 200,000 | ৳ 50,000 | **20.0%** | 🏆 **Bonus Qualified (+5% Salary Bonus)** |
| **Standard Savings** | ৳ 250,000 | ৳ 225,000 | ৳ 25,000 | **10.0%** | Normal Usage (Standard, no bonus) |
| **Increased Bill** | ৳ 250,000 | ৳ 270,000 | - ৳ 20,000 | **-8.0%** | Bill Increased (Negative saving) |

When $\ge 20\%$ saving is achieved:
> 🏆 **Salary Bonus Qualified!** This building achieved **20.0%** bill savings ($\ge 20\%$), qualifying **[Hall Responsible Name]** for a **+5% monthly salary bonus**.

---

## 6. Document Preview & Audit Workflow

### 6.1 Bill Copy Preview
- Switch to the **Bill Copy Preview** tab in the notebook.
- The uploaded photo or voucher is displayed directly on the screen with full zoom controls for instant verification.

### 6.2 Approval Lifecycle
1. **Draft**: Newly entered bill. Values can be updated freely.
2. **Audit & Confirm** (Button): Locked for auditing. Status changes to `Confirmed`.
3. **Approve / Mark as Paid** (Button - *Managers only*): Financial authorization indicating payment to the utility authority. Status changes to `Approved / Paid`.
4. **Reset to Draft** (Button): Reopens the record if an audit correction is needed.

---

## 7. Generating Building-Wise Vendor Bills in Accounting

Once a utility bill is audited and confirmed, you can generate an official **Vendor Bill** (`account.move` with `move_type='in_invoice'`) directly into Odoo Accounting:

1. On the Monthly Utility Bill form (in `Confirmed` or `Approved / Paid` state):
2. Ensure the **Vendor / Utility Provider** (e.g., *DESCO*) is selected.
3. Click the **Generate Vendor Bill** button in the header.
4. The system automatically creates a Vendor Bill in Accounting:
   - **Type**: Vendor Bill (`in_invoice`)
   - **Vendor**: Set to the selected Utility Provider.
   - **Building-Wise Amount**: Exactly matches the total bill of that building (e.g. if Bill This Month is ৳ 25,000, the bill total is **৳ 25,000**).
   - **Bill Copy Attachment**: The physical bill photo/PDF is automatically copied into the Vendor Bill's attachments.
5. **Smart Tracking**:
   - The top smart button (**Vendor Bill**) displays real-time payment status badges (*Not Paid*, *In Payment*, *Paid*).
   - Clicking the smart button immediately opens the generated bill in Accounting.

---

## 8. Official PDF Report & Voucher

1. Open any Monthly Bill record.
2. Click **Print > Monthly Utility Bill & Bonus Voucher**.
3. Generates a publication-grade A4 Portrait document containing:
   - Header with Building Name, Billing Period (e.g. *September 2026*), and Reference #.
   - Total Bill This Month (৳), Previous Month Bill (৳), Saved Amount, and Saving %.
   - **Green Salary Bonus Award Notification** verifying the 5% bonus eligibility.
   - **Level Wise Breakdown Table** detailing each floor's bill, previous bill, savings, and responsible staff.
   - **Embedded Official Bill Copy Proof** (reproducing the uploaded bill photo/document).
   - Dual sign-off boxes for the **Responsible Hall Officer** and **Provost / Administrator**.

---

## 9. Analytics, Graphs & Pivot Tables

- **List View**: Displays all monthly bills with color badges (Green for bonus qualifiers, Red for increased bills) and linked Vendor Bills.
- **Graph View**: Bar charts comparing monthly expenditure and savings across buildings.
- **Pivot View**: Matrix cross-tabulating Building $\times$ Year $\times$ Month with bill amounts and savings.
- **Search Filters**: Filters for `Bonus Qualified (>= 20% Saving)`, `Vendor Bill Created`, `Draft`, `Confirmed`, and `Approved / Paid`.

---

## 10. Smart & Trendy Utility Dashboard

Navigate to: **Utility > Dashboard** (or click the **Utility** app icon in the main menu).

### 10.1 Key Performance Indicators (KPIs)
- **Total Utility Spend**: Total spending for the active year with real-time monthly average.
- **Latest Month Bill**: Amount of the latest recorded bill, with an immediate trend chip comparing it to the previous month (e.g. `↓ 12.5% vs prev`).
- **Total Cost Savings**: Aggregated financial savings achieved against historical baselines.
- **Bonus Qualified Months**: Count of months and buildings that successfully hit the $\ge 20\%$ saving threshold, awarding a 5% salary bonus.

### 10.2 Interactive Month-to-Month Comparator
- **Side-by-Side Comparison**: Select **Month A (Base Month)** and **Month B (Comparison Month)** from the dropdown selectors.
- **Instant Metrics**:
  - Absolute variance in Taka (`৳ Difference`).
  - Percentage variance (`% Change`).
  - **Incentive Banner**: Displays whether Month A qualified for the 5% salary bonus compared to Month B.
- **Floor-by-Floor Comparison**: Expand the **Floor Breakdown** table to inspect Level 1, Level 2, etc., showing floor-specific costs, differences, and responsible personnel.

### 10.3 Dynamic Visualizations
- **Monthly Spend & Savings Trend**: Combo bar/line chart displaying monthly bills vs. previous month benchmarks vs. savings over all 12 months.
- **Building Cost Share**: Donut chart visualizing expenditure distribution across buildings.
- **Incentive Status Share**: Pie chart highlighting bonus-qualified months vs. standard usage vs. increased consumption.
- **Saving Champions**: Real-time leaderboard honoring Hall Responsibles who achieved the highest cost reductions.

