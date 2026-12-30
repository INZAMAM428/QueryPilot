"""Compare generated query results with independently written reference queries."""

import json

from app import Query, generate, run

CASES = [
    (
        "Show monthly revenue",
        "select substr(order_date,1,7),sum(revenue) from orders group by 1 order by 1",
    ),
    ("How many orders were placed?", "select count(id) from orders"),
    ("What is the average order value?", "select round(avg(revenue),2) from orders"),
    ("Total units sold", "select sum(quantity) from orders"),
    (
        "How many distinct buyers are there?",
        "select count(distinct customer_id) from orders",
    ),
    (
        "Top 5 products by revenue",
        "select product,sum(revenue) from products join orders on product_id=products.id group by product order by 2 desc limit 5",
    ),
    (
        "Orders by region",
        "select region,count(orders.id) from customers join orders on customer_id=customers.id group by region order by 2 desc",
    ),
    (
        "Show units sold by category",
        "select category,sum(quantity) from products join orders on product_id=products.id group by category order by 2 desc",
    ),
    (
        "Average revenue by product",
        "select product,round(avg(revenue),2) from products join orders on product_id=products.id group by 1 order by 2 desc",
    ),
    (
        "Monthly sales in North",
        "select substr(order_date,1,7),sum(revenue) from orders join customers on customers.id=customer_id where region='North' group by 1 order by 1",
    ),
    (
        "What is the turnover in South?",
        "select sum(revenue) from orders where customer_id in (select id from customers where region='South')",
    ),
    (
        "Bottom 2 categories by sales",
        "select category,sum(revenue) from products join orders on product_id=products.id group by category order by 2 limit 2",
    ),
    (
        "How many orders in West?",
        "select count(*) from orders join customers on customers.id=customer_id where region='West'",
    ),
    (
        "Which region had the most purchases?",
        "select region,count(*) from orders join customers on customers.id=customer_id group by region order by 2 desc limit 1",
    ),
    (
        "Monthly number of purchases",
        "select substr(order_date,1,7),count(*) from orders group by 1 order by 1",
    ),
    (
        "Revenue for January 2025",
        "select sum(revenue) from orders where order_date like '2025-01-%'",
    ),
    ("Total revenue", "select sum(revenue) from orders"),
    (
        "Unique customers by region",
        "select region,count(distinct customer_id) from customers join orders on customer_id=customers.id group by 1 order by 2 desc,1",
    ),
    (
        "Top 3 products by quantity",
        "select product,sum(quantity) from products join orders on product_id=products.id group by product order by 2 desc limit 3",
    ),
    (
        "Sales by category",
        "select category,sum(revenue) from products join orders on product_id=products.id group by category order by 2 desc",
    ),
]


def benchmark():
    rows = []
    for question, reference in CASES:
        target = run(Query(sql=reference))["rows"]
        entry = dict(question=question, reference=reference, match=False)
        try:
            sql = generate(Query(question=question))["sql"]
            entry.update(sql=sql, match=run(Query(sql=sql))["rows"] == target)
        except ValueError as e:
            entry["error"] = str(e)
        rows.append(entry)
    return dict(matched=sum(r["match"] for r in rows), total=len(rows), cases=rows)


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
