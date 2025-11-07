"""
浏览器自动化模块
使用 Playwright 实现浏览器控制
"""
import asyncio
import time
from pathlib import Path
from typing import Optional, Dict, Any
from playwright.async_api import async_playwright, Browser, Page, BrowserContext
import yaml
from dotenv import load_dotenv
import os
import logging

# 加载环境变量
load_dotenv()

class BrowserAutomation:
    """浏览器自动化类"""
    
    def __init__(self, config_path: str = "config.yaml"):
        """
        初始化浏览器自动化
        
        Args:
            config_path: 配置文件路径
        """
        self.config = self._load_config(config_path)
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.playwright = None
        
        # 设置日志
        self._setup_logging()
        
    def _load_config(self, config_path: str) -> Dict[str, Any]:
        """加载配置文件"""
        if not Path(config_path).exists():
            config_path = "config.example.yaml"
            logging.warning(f"配置文件不存在，使用示例配置: {config_path}")
        
        with open(config_path, 'r', encoding='utf-8') as f:
            config = yaml.safe_load(f)
        
        # 从环境变量加载凭证
        config['credentials']['username'] = os.getenv('USERNAME', config['credentials'].get('username', ''))
        config['credentials']['password'] = os.getenv('PASSWORD', config['credentials'].get('password', ''))
        
        return config
    
    def _setup_logging(self):
        """设置日志"""
        log_config = self.config.get('logging', {})
        log_level = getattr(logging, log_config.get('level', 'INFO'))
        log_file = log_config.get('file', 'logs/autobooking.log')
        
        # 创建日志目录
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        
        logging.basicConfig(
            level=log_level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file, encoding='utf-8'),
                logging.StreamHandler()
            ]
        )
    
    async def start_browser(self):
        """启动浏览器（可选使用Chrome现有用户资料夹）"""
        try:
            self.playwright = await async_playwright().start()
            browser_config = self.config.get('browser', {})

            headless = browser_config.get('headless', False)
            slow_mo = browser_config.get('slow_mo', 100)
            timeout_ms = browser_config.get('timeout', 30000)
            channel = browser_config.get('channel', 'chrome')
            use_chrome_profile = browser_config.get('use_chrome_profile', False)
            user_data_dir = browser_config.get('user_data_dir')

            if use_chrome_profile and user_data_dir:
                # 使用持久化上下文直接挂载到Chrome用户资料夹
                # Path(user_data_dir).mkdir(parents=True, exist_ok=True)
                self.context = await self.playwright.chromium.launch_persistent_context(
                    user_data_dir=user_data_dir,
                    accept_downloads=True,
                    headless=headless,
                    slow_mo=slow_mo,
                    viewport={'width': 1920, 'height': 1080},
                    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                    channel=channel,
                )
                self.browser = None
                logging.info(f"已以Chrome用户资料夹启动: {user_data_dir}")
            else:
                # 非持久化：新上下文（不复用Chrome资料夹）
                self.browser = await self.playwright.chromium.launch(
                    channel=channel,
                    headless=headless,
                    slow_mo=slow_mo
                )
                self.context = await self.browser.new_context(
                    viewport={'width': 1920, 'height': 1080},
                    user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                )

            self.page = await self.context.new_page()
            self.page.set_default_timeout(timeout_ms)

            logging.info("浏览器启动成功")
            
        except Exception as e:
            logging.error(f"启动浏览器失败: {e}")
            raise
    
    async def close_browser(self):
        """关闭浏览器"""
        try:
            if self.page:
                await self.page.close()
            if self.context:
                await self.context.close()
            if self.browser:
                await self.browser.close()
            if self.playwright:
                await self.playwright.stop()
            logging.info("浏览器已关闭")
        except Exception as e:
            logging.error(f"关闭浏览器时出错: {e}")
    
    async def login(self):
        """
        执行登录流程：仅访问登录URL，不输入凭证，后续等待2FA完成
        """
        try:
            website_config = self.config.get('website', {})
            login_url = website_config.get('login_url', website_config.get('url'))
            
            logging.info(f"正在访问登录页面: {login_url}")
            await self.page.goto(login_url)
            
            # 等待页面加载完成即可（不做任何表单操作）
            await self.page.wait_for_load_state('networkidle')
            logging.info("登录页面已加载，等待2FA认证...")
            
        except Exception as e:
            logging.error(f"登录阶段出错: {e}")
            raise
    
    async def wait_for_2fa(self):
        """
        等待用户完成2FA认证
        
        这个方法会等待用户手动完成2FA认证，检测认证完成的标志
        """
        try:
            two_factor_config = self.config.get('two_factor', {})
            timeout = two_factor_config.get('timeout', 300)
            check_interval = two_factor_config.get('check_interval', 2)
            website_config = self.config.get('website', {})
            # 优先使用 success_url_contains，其次回退到 website.url
            success_contains = (website_config.get('success_url_contains')
                                or website_config.get('url')
                                or '').strip()
            
            logging.info(f"等待2FA认证完成（最多等待 {timeout} 秒）...")
            logging.info("请在浏览器中完成2FA认证操作")
            
            start_time = time.time()
            
            while time.time() - start_time < timeout:
                # 检查是否已经通过认证（这里的检查逻辑需要根据实际网站调整）
                # 示例：检查是否跳转到登录后的页面
                current_url = self.page.url
                
                # 判断规则：current_url 包含配置中的目标片段（支持后缀/参数）
                if success_contains and success_contains.lower() in current_url.lower():
                    logging.info(f"2FA认证完成：当前URL匹配目标片段 -> {success_contains}")
                    await self.page.wait_for_load_state('networkidle')
                    return True
                # 若未配置 success_contains，则维持原有的非登录页粗略判断作为兜底
                if not success_contains and 'login' not in current_url.lower():
                    logging.info("2FA认证完成！")
                    await self.page.wait_for_load_state('networkidle')
                    return True
                
                await asyncio.sleep(check_interval)
            
            logging.error("2FA认证超时")
            return False
            
        except Exception as e:
            logging.error(f"等待2FA认证时出错: {e}")
            return False
    
    async def perform_booking(self):
        """
        执行抢场操作
        
        注意：这个方法需要根据实际网站结构进行调整
        """
        try:
            website_config = self.config.get('website', {})
            booking_config = self.config.get('booking', {})
            
            logging.info("开始执行抢场操作...")
            
            # 导航到抢场页面
            # 注意：这里需要根据实际网站调整URL和选择器
            booking_url = website_config.get('url', '')
            await self.page.goto(booking_url)
            await self.page.wait_for_load_state('networkidle')

            # 第一步：在设施类型下拉框中选择 Badminton
            try:
                selector_facility = '#edit-filters-facility-type'
                await self.page.wait_for_selector(selector_facility, state='attached', timeout=10000)
                # 优先按标签选择，失败则按值选择（3 对应 Badminton）
                try:
                    await self.page.select_option(selector_facility, label='Badminton')
                except Exception:
                    await self.page.select_option(selector_facility, value='3')
                logging.info('已在设施类型中选择 Badminton')
                # 等待可能的AJAX过滤完成
                await self.page.wait_for_load_state('networkidle')
            except Exception as e:
                logging.warning(f'选择 Badminton 失败，将继续后续步骤: {e}')
            
            # 第二步：点击搜索按钮以获取场地资料
            try:
                # 使用多种选择器策略（Drupal的ID是动态的，使用稳定的属性选择器）
                # 优先级：data-drupal-selector > name属性 > ID前缀匹配
                search_button_selectors = [
                    'input[data-drupal-selector="edit-filters-search"]',  # 最稳定：data属性
                    'input[name="search"][type="submit"]',  # name + type组合
                    'input[id^="edit-filters-search"]',  # ID前缀匹配（处理动态后缀）
                    '#edit-filters-search',  # 原始选择器（作为后备）
                ]
                
                # 关键步骤：等待 Drupal AJAX 绑定完成
                logging.info("等待 Drupal AJAX 绑定到搜索按钮...")
                await asyncio.sleep(0.5)
                
                clicked = False
                # 循环尝试所有选择器，直到成功点击
                for selector in search_button_selectors:
                    try:
                        logging.info(f"尝试使用选择器点击搜索按钮: {selector}")
                        # 将定位和点击合并为一个原子操作，并设置超时
                        # Playwright的 page.click 会自动等待元素可见并可交互
                        await self.page.click(selector, timeout=10000)
                        clicked = True
                        logging.info(f"成功点击搜索按钮 (使用选择器: {selector})")
                        break  # 成功点击后，跳出循环
                    except Exception as e:
                        logging.warning(f"使用选择器 {selector} 点击失败: {e}")
                        continue # 失败则尝试下一个选择器
                
                if not clicked:
                    raise Exception('所有点击方法和选择器都失败了')
                
                # 等待日历表格加载完成，这表示AJAX已成功刷新内容
                try:
                    calendar_selector = 'table[data-drupal-selector="edit-calendar"]'
                    logging.info(f"等待日历表格 '{calendar_selector}' 加载...")
                    # 等待元素可见，超时30秒
                    await self.page.wait_for_selector(calendar_selector, state='visible', timeout=30000)
                    logging.info("日历表格已加载，搜索结果已显示。")
                    # 额外等待网络空闲，确保所有资源都加载完毕
                    await self.page.wait_for_load_state('networkidle', timeout=10000)
                except Exception as wait_error:
                    logging.error(f"等待日历表格超时（30秒）: {wait_error}")
                    # 抛出异常，因为后续步骤依赖于表格内容
                    raise
                
            except Exception as e:
                logging.error(f'点击搜索按钮失败: {e}')
                # 尝试截图以便调试
                await self.take_screenshot('search_button_error.png')
                # 抛出异常以触发重试
                raise
            
            # 第三步：在日历表格中找到特定日期并点击
            try:
                # 计算目标日期：7天后的日期
                from datetime import datetime, timedelta
                target_date_obj = datetime.now() + timedelta(days=7)
                target_date = target_date_obj.strftime('%Y-%m-%d')
                logging.info(f"计算得出目标日期（7天后）: {target_date}")
                
                # 构造日期按钮的选择器
                # 根据HTML结构，按钮的 name 属性格式为 "select_date_YYYY-MM-DD"
                date_button_selector = f'input[name="select_date_{target_date}"]'
                
                # 等待日期按钮出现
                await self.page.wait_for_selector(date_button_selector, state='attached', timeout=10000)
                logging.info(f"已找到日期按钮: {target_date}")
                
                # 检查日期是否可用（通过检查可用性标签）
                # 查找包含该按钮的 td 元素，检查其中的可用性状态
                availability_check = await self.page.evaluate(f'''() => {{
                    const btn = document.querySelector('input[name="select_date_{target_date}"]');
                    if (!btn) return {{ found: false }};
                    
                    const td = btn.closest('td');
                    if (!td) return {{ found: true, available: false, reason: '无法找到父元素' }};
                    
                    // 查找可用性标签
                    const availLabel = td.querySelector('.availability');
                    if (!availLabel) return {{ found: true, available: true }};
                    
                    const isAvailable = !availLabel.classList.contains('not-available');
                    const statusText = availLabel.textContent.trim();
                    
                    return {{ 
                        found: true, 
                        available: isAvailable, 
                        status: statusText 
                    }};
                }}''')
                
                if not availability_check.get('found'):
                    raise Exception(f"未找到日期 {target_date} 的按钮")
                
                if not availability_check.get('available'):
                    status = availability_check.get('status', 'Not Available')
                    logging.warning(f"日期 {target_date} 当前状态: {status}")
                    # 可以选择继续尝试点击，或者直接返回失败
                    # 这里选择继续尝试
                
                # 等待 Drupal AJAX 绑定到日期按钮
                logging.info("等待 Drupal AJAX 绑定到日期按钮...")
                await asyncio.sleep(0.5)
                
                # 点击日期按钮
                await self.page.click(date_button_selector, timeout=10000)
                logging.info(f"已点击日期按钮: {target_date}")
                
                # 等待页面响应：检查日期输入框的 value 是否更新为目标日期
                date_input_selector = 'input[data-drupal-selector="edit-filters-date"]'
                logging.info(f"等待日期输入框更新为目标日期: {target_date}")
                
                try:
                    # 使用 wait_for_function 等待 value 属性变为目标日期
                    await self.page.wait_for_function(f'''(targetDate) => {{
                        const dateInput = document.querySelector('input[data-drupal-selector="edit-filters-date"]');
                        if (!dateInput) return false;
                        return dateInput.value === targetDate;
                    }}''', arg=target_date, timeout=30000)
                    
                    logging.info(f"日期输入框已更新为: {target_date}")
                    
                    # 额外等待网络空闲，确保时间段数据加载完成
                    await self.page.wait_for_load_state('networkidle', timeout=10000)
                    logging.info("日期选择完成，时间段界面已加载")
                    
                except Exception as date_update_error:
                    logging.error(f"等待日期输入框更新超时: {date_update_error}")
                    # 尝试读取当前值进行调试
                    current_value = await self.page.get_attribute(date_input_selector, 'value')
                    logging.error(f"当前日期输入框的值为: {current_value}, 期望值: {target_date}")
                    raise
                logging.info("日期选择完成，等待时间段界面加载...")
                
            except Exception as e:
                logging.error(f'选择日期失败: {e}')
                await self.take_screenshot('date_selection_error.png')
                raise
            
            # 第四步：选择场地（点击第一个未被禁用的场地按钮）
            try:
                logging.info("正在查找可用的场地按钮...")
                
                # 等待场地按钮加载
                facility_selector = 'input[data-drupal-selector^="edit-selection-facility-facilities-"][data-drupal-selector$="-select-facility"]'
                await self.page.wait_for_selector(facility_selector, state='attached', timeout=15000)
                logging.info("场地按钮已加载")
                
                # 使用 JavaScript 查找第一个未被禁用的场地按钮
                first_available_facility = await self.page.evaluate('''() => {
                    // 查找所有匹配的场地按钮
                    const buttons = document.querySelectorAll('input[data-drupal-selector^="edit-selection-facility-facilities-"][data-drupal-selector$="-select-facility"]');
                    
                    // 按HTML出现顺序遍历，找到第一个未被禁用的按钮
                    for (let btn of buttons) {
                        if (!btn.disabled) {
                            return {
                                found: true,
                                selector: btn.getAttribute('data-drupal-selector'),
                                name: btn.getAttribute('name'),
                                facilityType: btn.getAttribute('data-facility-type')
                            };
                        }
                    }
                    
                    return { found: false };
                }''')
                
                if not first_available_facility.get('found'):
                    raise Exception("未找到任何可用的场地按钮（所有按钮都被禁用）")
                
                facility_name = first_available_facility.get('name')
                facility_selector_attr = first_available_facility.get('selector')
                facility_type = first_available_facility.get('facilityType', '未知')
                
                logging.info(f"找到可用场地按钮: name={facility_name}, facility_type={facility_type}")
                
                # 等待页面稳定
                await asyncio.sleep(0.5)
                
                # 点击场地按钮
                facility_button_selector = f'input[name="{facility_name}"]'
                await self.page.click(facility_button_selector, timeout=10000)
                logging.info(f"已点击场地按钮: {facility_name}")
                
                # 等待时间段选择界面出现
                timeslot_wrapper_selector = '[data-drupal-selector="edit-selection-timeslot-wrapper"]'
                logging.info("等待时间段选择界面加载...")
                await self.page.wait_for_selector(timeslot_wrapper_selector, state='visible', timeout=30000)
                logging.info("时间段选择界面已加载")
                
                # 额外等待网络空闲，确保所有时间段数据加载完成
                await self.page.wait_for_load_state('networkidle', timeout=10000)
                
            except Exception as e:
                logging.error(f'选择场地失败: {e}')
                await self.take_screenshot('facility_selection_error.png')
                raise
            
            # 第五步：选择时间段（点击第一个未被禁用的时间段单选按钮）
            try:
                logging.info("正在查找可用的时间段...")
                
                # 等待时间段单选按钮加载（使用 data-drupal-selector 匹配模式）
                timeslot_radio_selector = 'input[data-drupal-selector^="edit-selection-timeslot-wrapper-timeslots-"]'
                await self.page.wait_for_selector(timeslot_radio_selector, state='attached', timeout=15000)
                logging.info("时间段单选按钮已加载")
                
                # 使用 JavaScript 查找第一个未被禁用的时间段按钮
                first_available_timeslot = await self.page.evaluate('''() => {
                    // 查找所有匹配的时间段单选按钮（按 data-drupal-selector 匹配）
                    const radios = document.querySelectorAll('input[data-drupal-selector^="edit-selection-timeslot-wrapper-timeslots-"]');
                    
                    // 按HTML出现顺序遍历，找到第一个未被禁用的按钮
                    for (let radio of radios) {
                        if (!radio.disabled) {
                            return {
                                found: true,
                                id: radio.id,
                                value: radio.value
                            };
                        }
                    }
                    
                    return { found: false };
                }''')
                
                if not first_available_timeslot.get('found'):
                    raise Exception("未找到任何可用的时间段（所有时间段都被禁用）")
                
                timeslot_id = first_available_timeslot.get('id')
                timeslot_value = first_available_timeslot.get('value')
                
                logging.info(f"找到可用时间段: id={timeslot_id}, value={timeslot_value}")
                
                # 等待页面稳定
                await asyncio.sleep(0.5)
                
                # 点击对应的 label 元素（通过 for 属性关联到 input 的 id）
                label_selector = f'label[for="{timeslot_id}"]'
                await self.page.click(label_selector, timeout=10000)
                logging.info(f"已点击时间段 label: {timeslot_value}")
                
                # 等待页面响应
                await self.page.wait_for_load_state('networkidle', timeout=10000)
                
            except Exception as e:
                logging.error(f'选择时间段失败: {e}')
                await self.take_screenshot('timeslot_selection_error.png')
                raise
            
            # 最后一步：点击 Reserve 按钮提交预约
            try:
                logging.info("正在提交预约...")
                
                # 等待提交按钮出现
                reserve_button_selector = 'input[data-drupal-selector="edit-selection-submit"][value="Reserve"]'
                await self.page.wait_for_selector(reserve_button_selector, state='attached', timeout=10000)
                logging.info("找到 Reserve 提交按钮")
                
                # 等待页面稳定
                await asyncio.sleep(0.5)
                
                # 点击提交按钮
                await self.page.click(reserve_button_selector, timeout=10000)
                logging.info("已点击 Reserve 按钮，等待预约结果...")
                
                # 等待预约结果（最多30秒）
                try:
                    await self.page.wait_for_load_state('networkidle', timeout=30000)
                    logging.info("预约请求已完成")
                except Exception as wait_error:
                    logging.warning(f"等待预约结果超时（30秒）: {wait_error}")
                
                # 额外等待确保页面稳定
                await asyncio.sleep(2)
                
                # 截图保存最终结果
                await self.take_screenshot('booking_final_result.png')
                
                logging.info("抢场操作完成")
                return True
                
            except Exception as e:
                logging.error(f"提交预约失败: {e}")
                await self.take_screenshot('reserve_button_error.png')
                return False
                
        except Exception as e:
            logging.error(f"抢场流程失败: {e}")
            return False
    
    async def take_screenshot(self, filename: str = None):
        """截图保存"""
        try:
            screenshots_dir = Path('screenshots')
            screenshots_dir.mkdir(exist_ok=True)
            
            if filename is None:
                filename = f"screenshot_{int(time.time())}.png"
            
            filepath = screenshots_dir / filename
            await self.page.screenshot(path=str(filepath))
            logging.info(f"截图已保存: {filepath}")
            
        except Exception as e:
            logging.error(f"截图失败: {e}")

