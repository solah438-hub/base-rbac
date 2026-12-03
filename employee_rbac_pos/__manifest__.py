{
    "name": "Employee RBAC POS",
    "version": "19.0.1.2.0",
    "category": "Sales/Point of Sale",
    "summary": "Named-user cash sales and independently approved returns",
    "author": "Employee RBAC contributors",
    "license": "LGPL-3",
    "depends": ["employee_rbac", "point_of_sale"],
    "data": [
        "security/ir.model.access.csv",
        "security/rules.xml",
        "data/job_profiles.xml",
        "views/cash_receipt.xml",
        "views/register_views.xml",
    ],
}
