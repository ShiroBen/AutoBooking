"""
主程序入口
"""
import argparse
import asyncio
import logging
import time
from src.browser_automation import BrowserAutomation
from src.scheduler import Scheduler

def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='自动抢场软件')
    parser.add_argument(
        '--mode',
        choices=['once', 'schedule'],
        default='schedule',
        help='运行模式: once=立即执行一次, schedule=定时执行'
    )
    parser.add_argument(
        '--config',
        default='config.yaml',
        help='配置文件路径（默认: config.yaml）'
    )
    parser.add_argument(
        '--time',
        help='执行时间，格式 HH:MM（仅用于schedule模式）'
    )
    
    args = parser.parse_args()
    
    if args.mode == 'once':
        # 立即执行一次
        asyncio.run(run_once(args.config))
    else:
        # 定时执行
        run_schedule(args.config, args.time)

async def run_once(config_path: str):
    """立即执行一次抢场任务"""
    automation = None
    try:
        automation = BrowserAutomation(config_path)
        booking_config = automation.config.get('booking', {})
        
        logging.info("=" * 50)
        logging.info("立即执行抢场任务")
        logging.info("=" * 50)
        
        # 启动浏览器
        await automation.start_browser()
        
        # 执行登录
        await automation.login()
        
        # 等待2FA认证
        if not await automation.wait_for_2fa():
            logging.error("2FA认证失败，任务终止")
            return
        
        # 执行抢场操作
        max_retries = booking_config.get('max_retries', 3)
        retry_interval = booking_config.get('retry_interval', 2)
        
        success = False
        for attempt in range(max_retries):
            logging.info(f"抢场尝试 {attempt + 1}/{max_retries}")
            
            if await automation.perform_booking():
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
        await automation.take_screenshot(f"booking_result_{int(time.time())}.png")
        
        # 不关闭浏览器，让进程保持运行状态
        logging.info("=" * 50)
        logging.info("预约流程已完成，浏览器保持打开状态")
        logging.info("按 Ctrl+C 可以退出程序并关闭浏览器")
        logging.info("=" * 50)
        
        # 进程休眠，保持浏览器打开
        try:
            while True:
                await asyncio.sleep(3600)  # 每小时检查一次，保持进程运行
        except KeyboardInterrupt:
            logging.info("收到退出信号，正在关闭浏览器...")
        
    except KeyboardInterrupt:
        logging.info("收到退出信号，正在关闭浏览器...")
    except Exception as e:
        logging.error(f"执行出错: {e}")
        if automation:
            await automation.take_screenshot(f"error_{int(time.time())}.png")
    finally:
        if automation:
            await automation.close_browser()

def run_schedule(config_path: str, target_time: str = None):
    """运行定时调度"""
    scheduler = Scheduler(config_path)
    
    if target_time:
        scheduler.schedule_booking(target_time)
    else:
        scheduler.schedule_booking()
    
    scheduler.run()

if __name__ == '__main__':
    main()

