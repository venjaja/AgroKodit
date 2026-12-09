import pymysql

# Compatibilidad garantizada de PyMySQL con Django 3.2 en EC2/RDS
pymysql.version_info = (1, 4, 6, "final", 0)
pymysql.install_as_MySQLdb()
