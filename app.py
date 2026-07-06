# calculator.py
import tkinter as tk
from tkinter import ttk, messagebox
import requests

GOLD_PRICE=4600
WORK_VYSHYVANKA=3100
WORK_INDIVIDUAL=3000
WORK_RING=6100
PACKAGING=3000
ENGRAVING=1500

def get_usd_rate():
    try:
        data=requests.get("https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?json",timeout=5).json()
        for c in data:
            if c["cc"]=="USD":
                return float(c["rate"])
    except:
        pass
    return 42.0

def to_float(v):
    return float(v.replace(",",".").strip())

def calculate():
    try:
        size=to_float(entry_size.get())
        width=to_float(entry_width.get())
        thickness=to_float(entry_thickness.get())
        delivery=to_float(entry_delivery.get()) if entry_delivery.get().strip() else 0

        w=width/10
        t=thickness/10
        length=((size*3.14)/10)+(width/10)*3
        weight=length*w*t*13

        gold_cost=weight*GOLD_PRICE

        if design_var.get()=="Вишиванка":
            work_per_gram=WORK_VYSHYVANKA
        elif design_var.get()=="Індивідуальний":
            work_per_gram=WORK_INDIVIDUAL
        else:
            work_per_gram=WORK_RING

        work_cost=weight*work_per_gram

        disc={"0":0,"7":0.07,"10":0.10,"15":0.15,"20":0.20}[discount_var.get()]
        discount=work_cost*disc
        work_after=work_cost-discount

        engraving=ENGRAVING if engraving_var.get() else 0
        usd=get_usd_rate()
        coating=float(coating_var.get())*usd

        total=gold_cost+work_after+PACKAGING+engraving+coating+delivery

        result.config(text=f"""Курс USD: {usd:.2f} грн
        
        

        result.config()
        
Вага виробу (585): {weight:.2f} г

Золото:
{gold_cost:,.2f} грн

Робота:
{work_cost:,.2f} грн

Знижка:
-{discount:,.2f} грн

Упаковка:
{PACKAGING:,.2f} грн

Гравіювання:
{engraving:,.2f} грн

Покриття:
{coating:,.2f} грн

Доставка:
{delivery:,.2f} грн

=====================
ДО СПЛАТИ:
{total:,.2f} грн
""")

        product = design_var.get()

        if product == "Каблучка":
            title = "Індивідуальна каблучка"
        else:
            title = f"Індивідуальна модель обручок «{product}»"

        preview.delete("1.0", tk.END)

        preview.insert(tk.END, f"""{title} ⚜️

Біле родоване золото 585 проби 💍

Ширина: {width} мм
Покриття: {coating_var.get()}$

Середня вага виробу:
{weight:.2f} г

Середня вартість виробу:
{total:,.0f} грн 💎
""")

    except Exception as e:
        messagebox.showerror("Помилка", str(e))




root=tk.Tk()
root.title("Калькулятор")
root.geometry("540x900")

tk.Label(root,text="Розмір (мм)").pack()
entry_size=tk.Entry(root); entry_size.pack()

tk.Label(root,text="Ширина (мм)").pack()
entry_width=tk.Entry(root); entry_width.pack()

tk.Label(root,text="Товщина (мм)").pack()
entry_thickness=tk.Entry(root); entry_thickness.pack()

tk.Label(root,text="Доставка (грн)").pack()
entry_delivery=tk.Entry(root); entry_delivery.pack()

tk.Label(root, text="Дизайн").pack(pady=(10, 0))

design_var = tk.StringVar()
design_box = ttk.Combobox(
    root,
    textvariable=design_var,
    state="readonly",
    values=[
        "Вишиванка",
        "Індивідуальний",
        "Каблучка"
    ]
)
design_box.current(0)
design_box.pack(fill="x", padx=20)

tk.Label(root, text="Знижка").pack(pady=(10, 0))

discount_var = tk.StringVar()
discount_box = ttk.Combobox(
    root,
    textvariable=discount_var,
    state="readonly",
    values=[
        "0",
        "7",
        "10",
        "15",
        "20"
    ]
)
discount_box.current(0)
discount_box.pack(fill="x", padx=20)

tk.Label(root, text="Покриття").pack(pady=(10, 0))

coating_var = tk.StringVar()
coating_box = ttk.Combobox(
    root,
    textvariable=coating_var,
    state="readonly",
    values=[
        "0",
        "50",
        "100",
        "200"
    ]
)
coating_box.current(0)
coating_box.pack(fill="x", padx=20)

engraving_var = tk.BooleanVar()

ttk.Checkbutton(
    root,
    text="Гравіювання (+1500 грн)",
    variable=engraving_var
).pack(pady=10)

preview = tk.Text(
    root,
    height=12,
    width=60,
    font=("Arial", 11)
)
#preview.pack(padx=15, pady=10)

tk.Label(root, text="📊 Технічний розрахунок", font=("Arial", 12, "bold")).pack()

result = tk.Text(root, height=14, width=60, font=("Arial", 11))
result.pack(padx=15, pady=5)


tk.Button(root,text="РОЗРАХУВАТИ",command=calculate,bg="#d4af37").pack(pady=10)
result=tk.Label(root,justify="left",font=("Arial",11))
result.pack()

root.mainloop()



