package io.github.maxrevdev.gdal;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.atomic.AtomicReference;

public final class ConcurrentLoaderProcess {
    public static void main(String[] args) throws Exception {
        CountDownLatch start = new CountDownLatch(1);
        AtomicReference<Throwable> failure = new AtomicReference<>();
        Runnable load = () -> {
            try { start.await(); Gdal.configureAll(); }
            catch (Throwable e) { failure.compareAndSet(null, e); }
        };
        Thread first = new Thread(load);
        Thread second = new Thread(load);
        first.start(); second.start(); start.countDown();
        first.join(); second.join();
        if (failure.get() != null) throw new AssertionError(failure.get());
        if (org.gdal.gdal.gdal.GetDriverCount() <= 100) throw new AssertionError("missing drivers");
    }
}
