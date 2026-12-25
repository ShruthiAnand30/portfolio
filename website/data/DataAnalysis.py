"""
Union Dining survey analysis (pandas + matplotlib).

Usage:
    pip install pandas openpyxl matplotlib
    python DataAnalysis.py "Union_Dining_Changes_Feedback.xlsx"

Outputs (in ./output):
    online_responses.csv, physical_ballots.csv   <- clean, database-ready tables
    union_dining_clean.xlsx                      <- same tables + codebook, one sheet each
    chart_1..5 .png                              <- charts
    Results are also printed to the console.
"""
import sys, os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

SRC = sys.argv[1] if len(sys.argv) > 1 else "Union_Dining_Changes_Feedback.xlsx"
OUT = "output"
os.makedirs(OUT, exist_ok=True)

# ------------------------------------------------------------------ 1. LOAD + CLEAN
online = pd.read_excel(SRC, sheet_name="Form Responses 1")
online.columns = ["submitted_at", "vote", "role", "fewer_restaurants",
                  "cheaper_smaller_portion", "comment", "contact_pref", "update_pref"]
online.insert(0, "id", range(1, len(online) + 1))
online["submitted_at"] = pd.to_datetime(online["submitted_at"]).dt.floor("s")

# keep Yes/No/Maybe; anything typed in by the respondent becomes "Free text"
# (the original wording is kept in *_raw so nothing is lost)
for col in ["fewer_restaurants", "cheaper_smaller_portion"]:
    online[col + "_raw"] = online[col]
    online[col] = online[col].where(online[col].isin(["Yes", "No", "Maybe"]) | online[col].isna(), "Free text")

physical = pd.read_excel(SRC, sheet_name="Physical Comments").iloc[:, :3]
physical.columns = ["vote", "has_comment", "comment"]
physical = physical.dropna(subset=["vote"])
physical["vote"] = physical["vote"].astype(str).str.strip()
physical["has_comment"] = physical["has_comment"].astype(str).str.strip()
physical = physical[physical["vote"].isin(["Yes", "No", "Abstain"])].reset_index(drop=True)  # drops the stray tally box
physical.insert(0, "id", range(1, len(physical) + 1))

# ------------------------------------------------------------------ 2. EXPORT DATABASE-READY FILES
online.to_csv(f"{OUT}/online_responses.csv", index=False, encoding="utf-8")
physical.to_csv(f"{OUT}/physical_ballots.csv", index=False, encoding="utf-8")
codebook = pd.DataFrame({
    "column": ["vote", "role", "fewer_restaurants", "cheaper_smaller_portion", "update_pref"],
    "original_question": [
        "Do you want these changes?",
        "Are you an Undergrad, Grad, Community Member or Faculty?",
        "Would you be more likely to support this plan if they were replacing fewer restaurants, 1 or 2 instead of 3?",
        "Would you be more likely to support if the meals were cheaper for less portion?",
        "Do you want to be updated about these changes?"]})
with pd.ExcelWriter(f"{OUT}/union_dining_clean.xlsx") as xw:
    online.to_excel(xw, sheet_name="online_responses", index=False)
    physical.to_excel(xw, sheet_name="physical_ballots", index=False)
    codebook.to_excel(xw, sheet_name="codebook", index=False)

# ------------------------------------------------------------------ 3. ANALYSIS
def pct(n, d): return round(100 * n / d, 1)

print("\n=== ONLINE RESULTS ===")
v = online["vote"].value_counts(); print(v.to_string(), "\n", (v / len(online) * 100).round(1).to_string())

print("\n=== PHYSICAL RESULTS ===")
pv = physical["vote"].value_counts(); print(pv.to_string(), f"\ntotal rows: {len(physical)}")

# combined (online 'No Comment' treated as abstain)
all_votes = pd.concat([
    pd.DataFrame({"source": "Online", "vote": online["vote"].replace({"No Comment": "Abstain"}), "comment": online["comment"]}),
    pd.DataFrame({"source": "Physical", "vote": physical["vote"], "comment": physical["comment"]})])
tab = all_votes.pivot_table(index="source", columns="vote", values="comment", aggfunc="size", fill_value=0)
tab.loc["Combined"] = tab.sum()
tab["pct_yes_of_decisive"] = (100 * tab["Yes"] / (tab["Yes"] + tab["No"])).round(1)
print("\n=== ONLINE vs PHYSICAL vs COMBINED ===\n", tab)
print("\ncomment rate:", all_votes.groupby("source")["comment"].apply(lambda s: round(100 * s.notna().mean(), 1)).to_dict())

print("\n=== FEWER RESTAURANTS (1 or 2 instead of 3) x VOTE ===")
fx = pd.crosstab(online["vote"], online["fewer_restaurants"].fillna("Blank"), margins=True); print(fx)
yes_now = (online.vote == "Yes").sum()
no_yes = ((online.vote == "No") & (online.fewer_restaurants == "Yes")).sum()
no_maybe = ((online.vote == "No") & (online.fewer_restaurants == "Maybe")).sum()
print(f"\nNo voters who said Yes to fewer: {no_yes} | Maybe: {no_maybe} (of {(online.vote=='No').sum()} No voters)")
print(f"Yes today: {yes_now} -> ceiling if 'Yes' flip: {yes_now+no_yes} -> incl. Maybe: {yes_now+no_yes+no_maybe}")
print(f"Yes voters not swayed by fewer replacements: {((online.vote=='Yes')&(online.fewer_restaurants=='No')).sum()}")

print("\n=== CHEAPER FOR SMALLER PORTION x VOTE ===")
print(pd.crosstab(online["vote"], online["cheaper_smaller_portion"].fillna("Blank"), margins=True))
print("\n=== VOTE BY ROLE ===")
print(pd.crosstab(online["role"].fillna("Not given"), online["vote"], margins=True))

# concern themes: keyword-coded; one response can hit several themes
txt = (online.comment.fillna("") + " " +
       online.fewer_restaurants_raw.where(online.fewer_restaurants == "Free text", "").fillna("") + " " +
       online.cheaper_smaller_portion_raw.where(online.cheaper_smaller_portion == "Free text", "").fillna("")).str.lower()
THEMES = {
    "Price / affordability / portions": ["price", "expens", "cheap", "afford", "cost", "portion", "overpriced"],
    "Keep Halal Shack": ["halal"],
    "Loss of variety / 3-to-1 / monopoly": ["variety", "monopol", "3 for 1", "more options", "fewer options", "one restaurant", "single", "only one"],
    "Keep Jimmy John's": ["jimmy", "jj"],
    "Keep Bird n Brine": ["bird"],
    "Want other chains / restaurants": ["chick", "panda", "chipotle", "taco bell", "subway", "boba", "ben and jerry", "ben & jerry", "burger"],
    "Process / transition / trust": ["sodexo", "timeline", "construction", "transition", "asked", "student worker", "input", "how long"],
    "Dietary / allergy / inclusivity": ["vegetarian", "gluten", "celiac", "allerg", "dietary", "inclusive", "kosher", "vegan"],
    "Wait times / speed / hours": ["wait", "quick", "lines", "10pm", "late night", "fast"],
}
rows = []
for theme, kws in THEMES.items():
    m = txt.apply(lambda t: any(k in t for k in kws))
    rows.append({"theme": theme, "mentions": m.sum(),
                 "from_No": (m & (online.vote == "No")).sum(),
                 "from_Yes": (m & (online.vote == "Yes")).sum(),
                 "from_NoComment": (m & (online.vote == "No Comment")).sum()})
themes = pd.DataFrame(rows).sort_values("mentions", ascending=False).reset_index(drop=True)
print("\n=== CONCERN THEMES ===\n", themes.to_string(index=False))
themes.to_csv(f"{OUT}/concern_themes.csv", index=False)

print("\n=== WANT UPDATES? ===\n", online.update_pref.fillna("Blank").value_counts().to_string())

# ------------------------------------------------------------------ 4. CHARTS
G, R, Y, B, AMB = "#2E8B57", "#C8553D", "#9AA0A6", "#3D6FB6", "#E0B33A"
plt.rcParams.update({"font.size": 12, "axes.spines.top": False, "axes.spines.right": False})
def save(fig, name): fig.tight_layout(); fig.savefig(f"{OUT}/{name}", dpi=200); plt.close(fig)

# chart 1: results by source
order = ["Combined", "Physical", "Online"]
fig, ax = plt.subplots(figsize=(10, 4.6)); left = np.zeros(3)
for vote, col in (("Yes", G), ("No", R), ("Abstain", Y)):
    vals = np.array([tab.loc[s, vote] for s in order]); tot = np.array([tab.loc[s, ["Yes", "No", "Abstain"]].sum() for s in order])
    p = vals / tot * 100; ax.barh(order, p, left=left, color=col, label=vote)
    for i, (pp, n) in enumerate(zip(p, vals)):
        if pp > 6: ax.text(left[i] + pp / 2, i, f"{pp:.0f}%\n({n})", ha="center", va="center", color="white", fontweight="bold")
    left += p
ax.set_xlim(0, 100); ax.set_xlabel("% of ballots"); ax.legend(ncol=3, loc="upper center", bbox_to_anchor=(.5, 1.15), frameon=False)
ax.set_title("Do you want these changes? Online vs physical ballots", pad=34, fontweight="bold")
save(fig, "chart_1_results_online_vs_physical.png")

# chart 2: fewer restaurants by vote
groups, labels = ["Yes", "No", "No Comment"], ["Voted Yes", "Voted No", "No Comment"]
cats = [("Yes", G), ("Maybe", AMB), ("No", R), ("Free text", B), ("Blank", Y)]
fig, ax = plt.subplots(figsize=(10, 5)); left = np.zeros(3)
for cat, col in cats:
    vals = np.array([fx.loc[g, cat] if cat in fx.columns else 0 for g in groups]); tot = np.array([fx.loc[g, "All"] for g in groups])
    p = vals / tot * 100; ax.barh(labels, p, left=left, color=col, label="Wrote own answer" if cat == "Free text" else cat)
    for i, (pp, n) in enumerate(zip(p, vals)):
        if pp > 7: ax.text(left[i] + pp / 2, i, f"{pp:.0f}% ({n})", ha="center", va="center", color="white", fontsize=10, fontweight="bold")
    left += p
ax.invert_yaxis(); ax.set_xlim(0, 100); ax.set_xlabel("% of group")
ax.legend(ncol=5, loc="upper center", bbox_to_anchor=(.5, 1.14), frameon=False,
          title="More likely to support if only 1 or 2 (not 3) were replaced?", title_fontsize=11)
ax.set_title("Fewer replacements: who is persuadable?", pad=48, fontweight="bold")
save(fig, "chart_2_fewer_restaurants_by_vote.png")

# chart 3: ceiling
vals = [yes_now, yes_now + no_yes, yes_now + no_yes + no_maybe]
fig, ax = plt.subplots(figsize=(9, 5))
bars = ax.bar(['Yes today', 'Max Yes if "Yes"\nanswers flip', 'Max Yes if "Yes" and\n"Maybe" answers flip'], vals, color=[Y, G, "#7FBF9B"], width=.6)
for b, x in zip(bars, vals): ax.text(b.get_x() + b.get_width() / 2, x + 6, f"{x}\n({x/len(online)*100:.0f}% of {len(online)})", ha="center", fontweight="bold")
ax.axhline(len(online) / 2, color="k", ls="--", lw=1); ax.set_ylim(0, 520); ax.set_ylabel("Online respondents")
ax.set_title("Ceiling on support if only 1–2 restaurants are replaced\n(upper bound, not a forecast)", fontweight="bold")
save(fig, "chart_3_support_ceiling.png")

# chart 4: themes
t = themes.iloc[::-1].reset_index(drop=True); y = np.arange(len(t)); left = np.zeros(len(t))
fig, ax = plt.subplots(figsize=(11, 5.6))
for colname, col, lab in (("from_No", R, "Voted No"), ("from_Yes", G, "Voted Yes"), ("from_NoComment", Y, "No Comment")):
    ax.barh(y, t[colname], left=left, color=col, label=lab); left += t[colname].values
for i, n in enumerate(t.mentions): ax.text(n + 1, i, str(n), va="center", fontweight="bold")
ax.set_yticks(y); ax.set_yticklabels(t.theme); ax.legend(frameon=False, loc="lower right")
ax.set_xlabel("Responses mentioning theme (keyword-coded; one response can hit several)")
ax.set_title("What students are concerned about", fontweight="bold")
save(fig, "chart_4_concern_themes.png")

# chart 5: portion question + roles
cp = online.cheaper_smaller_portion.value_counts()
rl = pd.crosstab(online.role.fillna("Not given"), online.vote); rl = rl.loc[rl.sum(axis=1).sort_values(ascending=False).index]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5), gridspec_kw={"width_ratios": [1, 1.2]})
ks = ["Yes", "Maybe", "No", "Free text"]
a1.bar(["Yes", "Maybe", "No", "Wrote\nown answer"], [cp.get(k, 0) for k in ks], color=[G, AMB, R, B])
for i, k in enumerate(ks): a1.text(i, cp.get(k, 0) + 4, str(cp.get(k, 0)), ha="center", fontweight="bold")
a1.set_title("Support if meals were cheaper\nbut smaller portion?", fontweight="bold")
x = np.arange(len(rl)); w = .27
for j, (c, col) in enumerate((("Yes", G), ("No", R), ("No Comment", Y))): a2.bar(x + (j - 1) * w, rl[c], w, color=col, label=c)
a2.set_xticks(x); a2.set_xticklabels(rl.index); a2.legend(frameon=False); a2.set_title("Vote by respondent type (online)", fontweight="bold")
save(fig, "chart_5_portion_question_and_roles.png")

print(f"\nDone. Files written to ./{OUT}/")