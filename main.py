import sys
from PySide6.QtWidgets import QApplication
from app.window import MainWindow


def main():
    app=QApplication(sys.argv)
    app.setApplicationName('JSZX无敌标题王')
    app.setOrganizationName('LocalProductivity')
    app.setStyle('Fusion')
    win=MainWindow()
    win.show()
    sys.exit(app.exec())

if __name__=='__main__': main()
