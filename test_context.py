"""检查前台场景的判断。不需要摄像头。运行：.venv\\Scripts\\python.exe test_context.py"""
import unittest

import context as c


class Classify(unittest.TestCase):
    def test_maps_in_browsers(self):
        self.assertEqual(c.classify("chrome.exe", "Chrome_WidgetWin_1", "Bundoora VIC - Google Maps - Google Chrome"), c.MAP)
        self.assertEqual(c.classify("msedge.exe", "Chrome_WidgetWin_1", "墨尔本 - Google 地图 - Microsoft Edge"), c.MAP)

    def test_powerpoint_only_while_presenting(self):
        self.assertEqual(c.classify("POWERPNT.EXE", "screenClass", "PowerPoint Slide Show - week5.pptx"), c.SLIDES)
        self.assertEqual(c.classify("POWERPNT.EXE", "PPTFrameClass", "week5.pptx - PowerPoint"), c.OTHER)

    def test_web_slides_and_video(self):
        self.assertEqual(c.classify("chrome.exe", "Chrome_WidgetWin_1", "Lecture 3 - Google Slides - Google Chrome"), c.SLIDES)
        self.assertEqual(c.classify("firefox.exe", "MozillaWindowClass", "Some talk - YouTube — Mozilla Firefox"), c.VIDEO)
        self.assertEqual(c.classify("vlc.exe", "Qt5QWindowIcon", "movie.mp4 - VLC media player"), c.VIDEO)

    def test_a_map_word_outside_a_browser_is_not_a_map(self):
        self.assertEqual(c.classify("notepad.exe", "Notepad", "google maps notes.txt - Notepad"), c.OTHER)


if __name__ == "__main__":
    unittest.main()
