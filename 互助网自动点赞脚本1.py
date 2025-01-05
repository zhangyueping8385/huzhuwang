import os
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog
from tkinter import ttk
import time
import re
import pickle
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.edge.options import Options as EdgeOptions
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import threading

# 全局变量
driver = None
stop_thread_event = threading.Event()
start_time = None
points_earned = 0
history_image_src = None
video_num = 0
video_watch_num = 0
newest_image_src = None


def is_valid_email_or_phone(input_str):
    email_pattern = r'^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$'
    phone_pattern = r'^\d{11}$'
    return re.match(email_pattern, input_str) or re.match(phone_pattern, input_str)


def switch_to_newest_window():
    all_handles = driver.window_handles
    driver.switch_to.window(all_handles[-1])


def close_current_window():
    driver.close()
    driver.switch_to.window(driver.window_handles[0])  # 切换回主窗口


def toggle_bilibili_inputs(visible):
    if visible:
        bilibili_username_label.grid(row=4, column=0, pady=10, sticky=tk.W + tk.E)
        bilibili_username_entry.grid(row=4, column=1, pady=10, sticky=tk.W + tk.E)
        bilibili_password_label.grid(row=5, column=0, pady=10, sticky=tk.W + tk.E)
        bilibili_password_entry.grid(row=5, column=1, pady=10, sticky=tk.W + tk.E)
    else:
        bilibili_username_label.grid_forget()
        bilibili_username_entry.grid_forget()
        bilibili_password_label.grid_forget()
        bilibili_password_entry.grid_forget()


def safely_quit_driver():
    global driver
    if driver:
        driver.quit()
        driver = None
    start_button.config(state=tk.NORMAL)
    stop_button.config(state=tk.DISABLED)


def five_minites_wait():
    try:
        element = WebDriverWait(driver, 2).until(EC.presence_of_element_located((By.XPATH, '//*[@id="FBLike"]/a')))
        if element:
            print("必须要休息五分钟了哦。。。。。。。。正在休息中。。。。。。。")
            time.sleep(310)  # 5分钟
            driver.refresh()
            try:
                WebDriverWait(driver, 3).until(
                    EC.element_to_be_clickable(
                        (By.XPATH, '//*[@class="swal2-confirm swal2-styled"]'))
                ).click()
            except:
                pass
    except:
        pass

def man_machine_verification():
    try:
        # 设置WebDriverWait的超时时间
        captcha_locator = (By.XPATH, '//*[@class="vp-tip"]')

        # 等待人机验证元素出现
        captcha_element = WebDriverWait(driver, 3).until(EC.element_to_be_clickable(captcha_locator))
        if captcha_element:
            print("出现人机验证，请手动点击")
            # 使用WebDriver的until方法等待元素消失，而不是固定等待
            if WebDriverWait(driver, 20000).until_not(EC.element_to_be_clickable(captcha_locator)):
                try:
                    WebDriverWait(driver, 3).until(
                        EC.element_to_be_clickable(
                            (By.XPATH, '//*[@class="swal2-confirm swal2-styled"]'))
                    ).click()
                except:
                    pass
                # 人机验证消失后继续操作
                print("人机验证已通过，继续下一步操作")
    except:
        print("没有出现人机验证......")
        pass


def handle_unfinished_tasks(newest_image_src=None):
    global points_earned  # 确保可以修改全局变量

    try:
        complete_buttom = WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, '//*[@class="swal2-confirm swal2-styled"]')))
        if complete_buttom:
            complete_buttom.click()
            print("出现‘已完成’，已经点击成功......")
            try:
                # ok 按钮
                ok_bottom = WebDriverWait(driver, 5).until(
                    EC.element_to_be_clickable((By.XPATH, '//*[@class="swal2-confirm swal2-styled"]')))
                if ok_bottom.is_displayed():
                    print("出现‘ok’，已经点击成功......此视频未点赞成功......选择跳过任务......")
                    ok_bottom.click()
            except:
                print("此视频点赞成功......")
                points_earned += integral
                update_points_label()
            finally:
                src_determine()
    except:
        pass


def src_determine():
    global history_image_src, newest_image_src
    # 使用判断src任务地址方法，来决定是否跳过任务
    # 获取最新的图片 src
    try:
        newest_image_src = driver.find_element(By.XPATH,
                                               '//*[@id="FBLike"]/table/tbody/tr[2]/td/center/img').get_attribute('src')
    except:
        newest_image_src = None

    if history_image_src != newest_image_src:
        print(f"两次任务不同，可以继续执行......上次任务src为："
              f"{history_image_src}, 这次任务src为："
              f"{newest_image_src}")
        # 更新历史图片src
        history_image_src = newest_image_src
    else:
        print(f"两次任务是一样的，需要跳过当前任务......"
              f"上次任务src为：{history_image_src}, "
              f"这次任务src为：{newest_image_src}")
        try:
            WebDriverWait(driver, 5).until(
                EC.element_to_be_clickable((By.XPATH, '//*[@class="swal2-confirm swal2-styled"]'))).click()
        except:
            pass

        WebDriverWait(driver, 10).until(EC.element_to_be_clickable((By.XPATH, '//*[@id="DoesLike"]/a'))).click()

def start_like_script(username, password, bilibili_username, bilibili_password):
    global driver, start_time, points_earned, integral, history_image_src, newest_image_src
    try:
        # 设置Chrome选项
        chrome_options = ChromeOptions()
        chrome_options.add_experimental_option('prefs', {
            "profile.default_content_setting_values.notifications": 2,
            "profile.default_content_setting_values.popups": 2
        })
        current_dir = Path(os.path.dirname(os.path.abspath(__file__)))
        # chrome_service = ChromeService(str(current_dir / "chromedriver.exe"))
        chrome_service = ChromeService("./chromedriver.exe")
        driver = webdriver.Chrome(service=chrome_service, options=chrome_options)
        driver.maximize_window()
        # 打开目标网页并登录
        driver.get("https://idiandian.xyz/home")
        driver.find_element(By.XPATH, '//*[@id="username"]').send_keys(username)
        driver.find_element(By.XPATH, '//*[@id="password"]').send_keys(password)
        driver.find_element(By.XPATH,'//*[@id="bodybg"]/table[2]/tbody/tr/td/table/tbody/tr/td/table/tbody/tr[2]/td/center/form/table/tbody/tr[3]/td/span/input').click()
        print("网站登录成功")
        time.sleep(2)
        try:
            driver.find_element(By.XPATH, '/html/body/div[2]/div/div[6]/button[1]').click()
            driver.find_element(By.XPATH, '/html/body/div[2]/div/div[6]/button[1]').click()
        except:
            pass


        # # 进入点赞界面
        xpaths = [
            '//*[@id="primary_nav_wrap"]/center/ul/li[2]/a',
            '//*[@id="earn-bilibili-points"]/div/img',
            '//*[@id="add-bilibili-videos"]/div/img'
        ]
        for xpath in xpaths:
            driver.find_element(By.XPATH, xpath).click()

        print(f"================================前置环境检测=================================================")
        five_minites_wait()
        man_machine_verification()
        five_minites_wait()

        try:
            WebDriverWait(driver, 3).until(
                EC.element_to_be_clickable(
                    (By.XPATH, '//*[@class="swal2-confirm swal2-styled"]'))
            ).click()
        except:
            pass

        # 处理特权按钮
        try:
            privilege_element = driver.find_element(By.XPATH, '/html/body/div[2]/div/div[6]/button[1]')
            if privilege_element.is_displayed():
                print("特权按钮出现，需要处理...")
                privilege_element.click()
        except:
            print("没有出现特权按钮...")

        time.sleep(2)

        # 登录Bilibili
        WebDriverWait(driver, 10).until(EC.element_to_be_clickable((By.XPATH, '//*[@id="FBBox"]/a'))).click()
        driver.switch_to.window(driver.window_handles[-1])
        WebDriverWait(driver, 10).until(
            EC.element_to_be_clickable((By.XPATH, '//*[@id="biliMainHeader"]/div/div/ul[2]/li[1]/li/div[1]/div/span'))
        ).click()
        time.sleep(2)
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.XPATH, '/html/body/div[8]/div/div[4]/div[2]/form/div[1]/input'))
        ).send_keys(bilibili_username)
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.XPATH, '/html/body/div[8]/div/div[4]/div[2]/form/div[3]/input'))
        ).send_keys(bilibili_password)
        driver.find_element(By.XPATH, '/html/body/div[8]/div/div[4]/div[2]/div[2]/div[2]').click()
        time.sleep(1)

        # 提示用户手动完成点赞
        driver.execute_script("alert('请在接下来的15秒内完成Bilibili的登录及手动点赞操作。');")
        time.sleep(40)
        driver.switch_to.window(driver.window_handles[0])

        # handle_unfinished_tasks(newest_image_src)

        # 启动计时器
        start_time = time.time()
        update_elapsed_time()

        # 初始化计时器变量
        operation_start_time = time.time()
        video_num = 0

        while True:
            print(
                f"================================正在点赞第{video_num + 1}个视频=================================================")
            # 检测是否有等待五分钟
            five_minites_wait()
            # 检测是否有人机验证
            man_machine_verification()
            # 检测是否有已完成等按钮
            handle_unfinished_tasks(newest_image_src)
            # src_determine()
            five_minites_wait()

            # 检查是否达到25分钟
            # if time.time() - operation_start_time >= 25 * 60:
            #     print("达到25分钟操作时间，休息3分钟...")
            #     time.sleep(3 * 60)  # 休息5分钟
            #     operation_start_time = time.time()  # 重置计时器

            ok_bottom = WebDriverWait(driver, 15).until(EC.element_to_be_clickable((By.XPATH, '//*[@id="FBBox"]/a')))

            try:
                if ok_bottom:
                    ok_bottom.click()
            except:
                pass

            # 切换窗口
            driver.switch_to.window(driver.window_handles[-1])
            # driver.refresh()
            time.sleep(2)
            # 滚动到点赞按钮位置
            driver.execute_script("window.scrollBy(0,300)")  # 滚动到点赞位置
            time.sleep(1)

            try:
                # 点击点赞图标
                praise_bottom = WebDriverWait(driver, 2).until(EC.element_to_be_clickable((By.XPATH,
                                                                                           '//*[@class="video-like video-toolbar-left-item"] | //*[@class="video-like-info video-toolbar-item-text"]')))
                if praise_bottom:
                    praise_bottom.click()
                    time.sleep(1)
                    print("已执行点赞按钮......进行下面测试......")
                    driver.switch_to.window(driver.window_handles[0])  # 切换回主窗口
                    handle_unfinished_tasks(newest_image_src)

            except:
                print("视频已经点过赞了 或者 验证码出现......")
                driver.switch_to.window(driver.window_handles[0])  # 切换回主窗口
                handle_unfinished_tasks(newest_image_src)
                # 使用判断src任务地址方法，来决定是否跳过任务

            video_num += 1

    except Exception as e:
        if not stop_thread_event.is_set():
            print(f"老板,程序发生错误,具体原因: {e}")


def save_credentials(website, username, password):
    credentials = {website: {'username': username, 'password': password}}
    with open(f'{website}_credentials.pkl', 'wb') as f:
        pickle.dump(credentials, f)


def load_credentials(website):
    try:
        with open(f'{website}_credentials.pkl', 'rb') as f:
            credentials = pickle.load(f)
        return credentials[website]['username'], credentials[website]['password']
    except (FileNotFoundError, KeyError):
        return '', ''


def update_elapsed_time():
    if start_time is not None:
        elapsed_time = time.time() - start_time
        hours, remainder = divmod(elapsed_time, 3600)
        minutes, seconds = divmod(remainder, 60)
        elapsed_time_label.config(text=f"已用时间: {int(hours):02}:{int(minutes):02}:{int(seconds):02}")
        if not stop_thread_event.is_set():
            elapsed_time_label.after(1000, update_elapsed_time)


def update_points_label():
    points_label.config(text=f"已赚积分: {points_earned}")


def start_script():
    global start_time, stop_thread_event

    username = username_entry.get()
    password = password_entry.get()

    if not username or not password:
        messagebox.showerror("Error", "请输入账号和密码。")
        return

    save_credentials('mutualhelp', username, password)

    bilibili_username = bilibili_username_entry.get()
    bilibili_password = bilibili_password_entry.get()

    start_button.config(state=tk.DISABLED)
    stop_button.config(state=tk.NORMAL)

    save_credentials('bilibili', bilibili_username, bilibili_password)
    threading.Thread(target=start_like_script,
                     args=(username, password, bilibili_username, bilibili_password)).start()



def stop_script():
    stop_thread_event.set()
    safely_quit_driver()
    start_button.config(state=tk.NORMAL)
    stop_button.config(state=tk.DISABLED)


# GUI布局
root = tk.Tk()
root.title("积分任务脚本")

frame = ttk.Frame(root, padding="10")
frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

task_var = tk.StringVar(value='观看')
task_label = ttk.Label(frame, text="选择任务:")
task_label.grid(row=0, column=0, pady=10, sticky=tk.W)
task_combobox = ttk.Combobox(frame, textvariable=task_var, values=('点赞', '观看'), state="readonly")
task_combobox.grid(row=0, column=1, pady=10, sticky=tk.W + tk.E)

username_label = ttk.Label(frame, text="互助网账号:")
username_label.grid(row=1, column=0, pady=10, sticky=tk.W)
username_entry = ttk.Entry(frame)
username_entry.grid(row=1, column=1, pady=10, sticky=tk.W + tk.E)

password_label = ttk.Label(frame, text="互助网密码:")
password_label.grid(row=2, column=0, pady=10, sticky=tk.W)
password_entry = ttk.Entry(frame, show="*")
password_entry.grid(row=2, column=1, pady=10, sticky=tk.W + tk.E)

bilibili_username_label = ttk.Label(frame, text="Bilibili账号:")
bilibili_username_entry = ttk.Entry(frame)

bilibili_password_label = ttk.Label(frame, text="Bilibili密码:")
bilibili_password_entry = ttk.Entry(frame, show="*")

task_combobox.bind("<<ComboboxSelected>>", lambda event: toggle_bilibili_inputs(task_var.get() == '点赞'))

start_button = ttk.Button(frame, text="开始任务", command=start_script)
start_button.grid(row=6, column=0, pady=10, sticky=tk.W + tk.E)

stop_button = ttk.Button(frame, text="停止任务", command=stop_script, state=tk.DISABLED)
stop_button.grid(row=6, column=1, pady=10, sticky=tk.W + tk.E)

elapsed_time_label = ttk.Label(frame, text="已用时间: 00:00:00")
elapsed_time_label.grid(row=7, column=0, pady=10, columnspan=2, sticky=tk.W)

points_label = ttk.Label(frame, text="已赚积分: 0")
points_label.grid(row=8, column=0, pady=10, columnspan=2, sticky=tk.W)

root.grid_columnconfigure(0, weight=1)

# 在启动时加载保存的账号密码
mutualhelp_username, mutualhelp_password = load_credentials('mutualhelp')
username_entry.insert(0, mutualhelp_username)
password_entry.insert(0, mutualhelp_password)

bilibili_username, bilibili_password = load_credentials('bilibili')
bilibili_username_entry.insert(0, bilibili_username)
bilibili_password_entry.insert(0, bilibili_password)

root.mainloop()
