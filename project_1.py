import streamlit as st
import pandas as pd
from sqlalchemy import create_engine, text
from datetime import date

# ---------------- DB ----------------
engine = create_engine(
    "postgresql+psycopg2://postgres:123AKA123@localhost:5432/pro"
)

# ---------------- LOGIN ----------------
def login_page():
    st.title("Sales Management System")

    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if st.button("Login"):
        with engine.connect() as conn:
            user = conn.execute(
                text("""
                    SELECT * FROM users
                    WHERE username=:u AND password=:p
                """),
                {"u": username, "p": password}
            ).fetchone()

        if user:
            st.session_state.logged_in = True
            st.session_state.role = user.role
            st.session_state.branch_id = user.branch_id
            st.session_state.username = user.username
            st.rerun()
        else:
            st.error("Invalid login")


# ---------------- DASHBOARD ----------------
def dashboard():
    st.subheader("📊 Dashboard")

    role = st.session_state.role
    branch_id = st.session_state.branch_id

    query = """
        SELECT cs.*, b.branch_name
        FROM customer_sales cs
        JOIN branches b ON cs.branch_id = b.branch_id
        WHERE 1=1
    """

    params = {}

    default_start = date(2023, 1, 1)
    default_end = date.today()

    # ---------------- SUPER ADMIN FILTERS ----------------
    if role == "Super Admin":

        with engine.connect() as conn:
            branches = pd.read_sql("SELECT * FROM branches", conn)
            products = pd.read_sql(
                "SELECT DISTINCT product_name FROM customer_sales",
                conn
            )

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            selected_branch = st.selectbox(
                "Branch",
                ["All"] + branches["branch_name"].tolist()
            )

        with col2:
            selected_product = st.selectbox(
                "Product",
                ["All"] + products["product_name"].dropna().tolist()
            )

        with col3:
            start_date = st.date_input("Start Date", value=default_start)

        with col4:
            end_date = st.date_input("End Date", value=default_end)

        if selected_branch != "All":
            query += " AND b.branch_name = :branch"
            params["branch"] = selected_branch

        if selected_product != "All":
            query += " AND cs.product_name = :product"
            params["product"] = selected_product

        query += " AND cs.date BETWEEN :start AND :end"
        params["start"] = start_date
        params["end"] = end_date

    # ---------------- BRANCH ADMIN ----------------
    else:

        with engine.connect() as conn:
            products = pd.read_sql(
                text("SELECT DISTINCT product_name FROM customer_sales WHERE branch_id=:b"),
                conn,
                params={"b": branch_id}
            )

        col1, col2, col3 = st.columns(3)

        with col1:
            selected_product = st.selectbox(
                "Product",
                ["All"] + products["product_name"].dropna().tolist()
            )

        with col2:
            start_date = st.date_input("Start Date", value=default_start)

        with col3:
            end_date = st.date_input("End Date", value=default_end)

        query += " AND cs.branch_id = :bid"
        params["bid"] = branch_id

        if selected_product != "All":
            query += " AND cs.product_name = :product"
            params["product"] = selected_product

        query += " AND cs.date BETWEEN :start AND :end"
        params["start"] = start_date
        params["end"] = end_date

    # ---------------- FETCH DATA ----------------
    with engine.connect() as conn:
        df = pd.read_sql(text(query), conn, params=params)

    # ---------------- METRICS (₹ FORMAT) ----------------
    if not df.empty:
        gross = df["gross_sales"].sum()
        received = df["received_amount"].sum()
        pending = df["pending_amount"].sum()

        pending_percent = (pending / gross * 100) if gross > 0 else 0

        c1, c2, c3, c4 = st.columns([3,3,3,1.5])

        c1.metric("Overall Revenenue (Gross)", f"₹ {gross:,.0f}")
        c2.metric("Total Received Amount", f"₹ {received:,.0f}")
        c3.metric("Total Pending amount", f"₹ {pending:,.0f}")
        c4.metric("Pending Pct", f"{pending_percent:.0f}%")

        st.dataframe(df, use_container_width=True)
    else:
        st.warning("No data found")


# ---------------- NEW SALE ----------------
def new_sale():

    st.subheader("➕ New Sale")

    role = st.session_state.role

    with engine.connect() as conn:
        branches = pd.read_sql(
            "SELECT branch_id, branch_name FROM branches",
            conn
        )

    # Super Admin
    if role == "Super Admin":

        selected_branch = st.selectbox(
            "Branch",
            branches["branch_name"].tolist()
        )

        branch_id = int(branches.loc[
            branches["branch_name"] == selected_branch,
            "branch_id"
        ].iloc[0]
        )

    # Branch Admin
    else:

        branch_id = st.session_state.branch_id

        branch_name = branches.loc[
            branches["branch_id"] == branch_id,
            "branch_name"
        ].iloc[0]

        st.info(f"Branch Locked : {branch_name}")

    # Sale Details
    name = st.text_input("Customer Name")
    mobile = st.text_input("Mobile Number")
    product = st.text_input("Product Name")

    gross = st.number_input(
        "Gross Sales",
        min_value=0.0,
        step=100.0
    )

    sale_date = st.date_input(
        "Date",
        value=date.today()
    )

    status = st.selectbox(
        "Status",
        ["Open", "Close"]
    )

    if st.button("Save Sale"):

        with engine.begin() as conn:

            sale_id = conn.execute(
                text("""
                    SELECT COALESCE(MAX(sale_id),0)+1
                    FROM customer_sales
                """)
            ).scalar()

            conn.execute(
                text("""
                    INSERT INTO customer_sales(
                        sale_id,
                        branch_id,
                        date,
                        name,
                        mobile_number,
                        product_name,
                        gross_sales,
                        received_amount,
                        status
                    )
                    VALUES(
                        :sale_id,
                        :branch_id,
                        :date,
                        :name,
                        :mobile,
                        :product,
                        :gross,
                        0,
                        :status
                    )
                """),
                {
                    "sale_id": sale_id,
                    "branch_id": branch_id,
                    "date": sale_date,
                    "name": name,
                    "mobile": mobile,
                    "product": product,
                    "gross": gross,
                    "status": status
                }
            )

        st.success("✅ Sale Added Successfully")
# ---------------- PAYMENT ----------------
def payment_tab():
    st.subheader("💰 New Payment")

    role = st.session_state.role
    branch_id = st.session_state.branch_id

    with engine.connect() as conn:
        if role == "Super Admin":
            sales = pd.read_sql(
                text("SELECT sale_id FROM customer_sales"),
                conn
            )
        else:
            sales = pd.read_sql(
                text("SELECT sale_id FROM customer_sales WHERE branch_id=:b"),
                conn,
                params={"b": branch_id}
            )

    sale_id = st.selectbox("Sale ID", sales["sale_id"])
    amount = st.number_input("Amount Paid", min_value=0.0)
    method = st.selectbox("Method", ["Cash", "Card", "UPI"])
    pay_date = st.date_input("Date", value=date.today())

    if st.button("Save Payment"):
        with engine.begin() as conn:
            pay_id = conn.execute(
                text("SELECT COALESCE(MAX(payment_id),0)+1 FROM payment_splits")
            ).scalar()

            conn.execute(
                text("""
                    INSERT INTO payment_splits(
                        payment_id, sale_id,
                        payment_date, amount_paid, payment_method
                    )
                    VALUES(
                        :pid, :sid, :date, :amt, :method
                    )
                """),
                {
                    "pid": pay_id,
                    "sid": sale_id,
                    "date": pay_date,
                    "amt": amount,
                    "method": method
                }
            )

        st.success("Payment saved successfully")


# ---------------- QUERY ----------------
def query_tab():
    st.subheader("🔍 Query Page")

    queries = {
        "All Sales": "SELECT * FROM customer_sales;",
        "Branches": "SELECT * FROM branches;",
        "Payments": "SELECT * FROM payment_splits;",
        "Open Satatus": "SELECT * FROM customer_sales customer_sales Where status = 'Open';",
        "Total Sales All Branches" :"SELECT SUM(gross_sales) as total_gross_sales FROM  customer_sales; ",
        " Total Received Amount":"SELECT SUM(received_amount) as total_received_amount FROM  customer_sales;",
        " Total Pending Amount":"SELECT SUM(pending_amount) as total_pending_amount FROM  customer_sales;",
        "Overal Gross average":"SELECT AVG (gross_sales)as average_sales FROM customer_sales;",
        "Sales with Branch Name":"SELECT c.*,b.branch_name FROM customer_sales c INNER JOIN branches b ON"
                                  " c.branch_id = b.branch_id;",
        "Branch-wise Total Gross Sales":"SELECT b.branch_name, SUM (c.gross_sales) AS total_gross_sales FROM branches b LEFT "
                                           " JOIN customer_sales c ON b.branch_id = c.branch_id GROUP BY b.branch_name",
        " Sales Along with Payment Method":"SELECT c.*,p.payment_method FROM customer_sales c;"
                                             " INNER JOIN payment_splits p ON c.sale_id = p.sale_id ;",

        "Sales With Branch Admin Name":"SELECT C.*,b.branch_admin_name FROM customer_sales c INNER JOIN branches b ON c.branch_id = b.branch_id;",
        "Pending Amount is Greater than 5000":"SELECT * FROM customer_sales WHERE pending_amount >5000;",
        " Top 3 Highest Gross sales":"SELECT * FROM customer_sales  ORDER BY gross_sales DESC LIMIT 3;",
        "  Payment Method-Wise total Collection" :"SELECT payment_method,SUM(amount_paid) AS total_collection FROM "
                                                   "payment_splits GROUP BY payment_method"


    } 

    selected = st.selectbox("Select Query", list(queries.keys()))

    if st.button("Run"):
        with engine.connect() as conn:
            df = pd.read_sql(text(queries[selected]), conn)
        st.dataframe(df)


# ---------------- MAIN APP ----------------
def main_app():

    st.sidebar.title("Navigation")

    role = st.session_state.role

    if role == "Super Admin":
        menu = st.sidebar.radio(
            "Go to",
            ["Dashboard", "New Sale", "Payment", "Query"]
        )
    else:
        menu = st.sidebar.radio(
            "Go to",
            ["Dashboard", "New Sale", "Payment"]
        )

    if menu == "Dashboard":
        dashboard()
    elif menu == "New Sale":
        new_sale()
    elif menu == "Payment":
        payment_tab()
    elif menu == "Query":
        query_tab()

    st.sidebar.markdown("---")

    if st.sidebar.button("Logout"):
        st.session_state.clear()
        st.rerun()


# ---------------- RUN ----------------
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False

if not st.session_state.logged_in:
    login_page()
else:
    main_app()