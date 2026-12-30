"""Initialize PyMySQL as MySQLdb drop-in replacement for Django MySQL support."""
import pymysql

pymysql.install_as_MySQLdb()
