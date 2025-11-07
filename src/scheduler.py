"""
定时任务调度模块
使用 schedule 库实现定时执行
"""
import schedule
import time
import asyncio
from datetime import datetime, timedelta
from typing import Callable
import logging
from src.browser_automation import BrowserAutomation

class Scheduler:
    """定时任务调度器"""
    
    def __init__(self, config_path: str = "config.yaml"):
        """
        初始化调度器
        
        Args:
            config_path: 配置文件路径
        """
        self.config_path = config_path
        self.automation = None
    
    def schedule_booking(self, target_time: str = None):
        """
        安排抢场任务
        
        Args:
            target_time: 目标时间，格式 "HH:MM"，如果为None则从配置文件读取
        """
        if target_time is None:
            automation = BrowserAutomation(self.config_path)
            booking_config = automation.config.get('booking', {})
            target_time = booking_config.get('target_time', '08:00')
        
        logging.info(f"已安排抢场任务，执行时间: {target_time}")
        
        # 安排每天在指定时间执行
        schedule.every().day.at(target_time).do(self._run_booking_task)
    
    def schedule_booking_advanced(self, days: list = None, time: str = None):
        """
        高级调度：指定星期几执行
        
        Args:
            days: 星期几的列表，例如 ['monday', 'friday']
            time: 执行时间，格式 "HH:MM"
        """
        automation = BrowserAutomation(self.config_path)
        booking_config = automation.config.get('booking', {})
        
        if time is None:
            time = booking_config.get('target_time', '08:00')
        
        if days is None:
            days = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday']
        
        for day in days:
            getattr(schedule.every(), day).at(time).do(self._run_booking_task)
            logging.info(f"已安排 {day} {time} 执行抢场任务")
    
    def _run_booking_task(self):
        """执行抢场任务（同步包装器）"""
        try:
            logging.info("=" * 50)
            logging.info("开始执行抢场任务")
            logging.info("=" * 50)
            
            # 运行异步任务
            asyncio.run(self._async_booking_task())
            
        except Exception as e:
            logging.error(f"执行抢场任务时出错: {e}")
    
    async def _async_booking_task(self):
        """异步抢场任务"""
        self.automation = None
        try:
            # 创建自动化实例
            self.automation = BrowserAutomation(self.config_path)
            booking_config = self.automation.config.get('booking', {})
            
            # 提前准备时间
            prep_time = booking_config.get('preparation_time', 300)
            logging.info(f"提前 {prep_time} 秒开始准备...")
            await asyncio.sleep(prep_time)
            
            # 启动浏览器
            await self.automation.start_browser()
            
            # 执行登录
            await self.automation.login()
            
            # 等待2FA认证
            if not await self.automation.wait_for_2fa():
                logging.error("2FA认证失败，任务终止")
                return
            
            # 执行抢场操作（带重试）
            max_retries = booking_config.get('max_retries', 3)
            retry_interval = booking_config.get('retry_interval', 2)
            
            success = False
            for attempt in range(max_retries):
                logging.info(f"抢场尝试 {attempt + 1}/{max_retries}")
                
                if await self.automation.perform_booking():
                    success = True
                    logging.info("抢场成功！")
                    break
                else:
                    if attempt < max_retries - 1:
                        logging.info(f"等待 {retry_interval} 秒后重试...")
                        await asyncio.sleep(retry_interval)
            
            if not success:
                logging.error("所有抢场尝试均失败")
            
            # 保存截图
            await self.automation.take_screenshot(f"booking_result_{int(time.time())}.png")
            
            # 等待一段时间后关闭浏览器（可选）
            await asyncio.sleep(5)
            
        except Exception as e:
            logging.error(f"抢场任务执行出错: {e}")
            if self.automation:
                await self.automation.take_screenshot(f"error_{int(time.time())}.png")
        finally:
            if self.automation:
                await self.automation.close_browser()
            
            logging.info("=" * 50)
            logging.info("抢场任务完成")
            logging.info("=" * 50)
    
    def run(self):
        """运行调度器（阻塞）"""
        logging.info("定时任务调度器已启动")
        logging.info("等待执行时间...")
        
        try:
            while True:
                schedule.run_pending()
                time.sleep(1)
        except KeyboardInterrupt:
            logging.info("收到停止信号，正在关闭调度器...")
            if self.automation:
                asyncio.run(self.automation.close_browser())

