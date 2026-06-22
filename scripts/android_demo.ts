// scripts/android_demo.ts
// Android exploration demo using @midscene/android
import 'dotenv/config';
import {
  AndroidAgent,
  AndroidDevice,
  getConnectedDevices,
} from '@midscene/android';

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function main() {
  console.log('Connecting to Android device...');
  
  const devices = await getConnectedDevices();
  if (devices.length === 0) {
    console.error('No Android devices connected');
    process.exit(1);
  }
  
  console.log(`Found ${devices.length} device(s)`);
  const device = new AndroidDevice(devices[0].udid);
  
  const agent = new AndroidAgent(device, {
    aiActionContext: 'If any popup appears, close it. If login page appears, close it.',
  });
  
  await device.connect();
  console.log('Connected to device');
  
  // Example: Open settings and explore
  console.log('Opening Settings...');
  await agent.aiAct('open Settings app');
  await sleep(2000);
  
  // Query page info
  const pageInfo = await agent.aiQuery(
    '{app_name: string, screen_title: string}'
  );
  console.log('Page info:', pageInfo);
  
  // Assert
  await agent.aiAssert('This is the Settings screen');
  
  console.log('Demo complete');
}

main().catch(console.error);
