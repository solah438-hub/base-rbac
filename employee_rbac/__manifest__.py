{
    "name": "Employee RBAC",
    "version": "19.0.1.1.0",
    "category": "Administration",
    "summary": "Scoped employee roles and policy administration",
    "author": "Employee RBAC contributors",
    "license": "LGPL-3",
    "depends": ["hr", "web"],
    "data": [
        "security/groups.xml",
        "security/ir.model.access.csv",
        "security/rules.xml",
        "views/policy_views.xml",
    ],
    "application": True,
}
