import investpy

try:
    print("Connecting to Investing.com...")

    df = investpy.get_index_historical_data(
        index="VN",
        country="vietnam",
        from_date="01/12/2025",
        to_date="31/12/2025",
        interval="Daily"
    )

    print("\n===== INVESTING.COM DATA =====")
    print(df.to_string())

    print("\n===== COLUMNS =====")
    print(df.columns.tolist())

    print("\n===== DATA TYPES =====")
    print(df.dtypes)

    print("\n===== NUMBER OF ROWS =====")
    print(len(df))

    # Lưu dữ liệu để đối chiếu
    df.to_csv("investing_test_data.csv")

    print("\nData exported successfully!")

except Exception as e:
    print("\nConnection failed:")
    print(type(e).__name__)
    print(str(e))