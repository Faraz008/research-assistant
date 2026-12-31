import multiprocessing
import runpy


def start():
    runpy.run_module("scripts.worker", run_name="__main__")


if __name__ == "__main__":
    processes = [multiprocessing.Process(target=start) for _ in range(3)]
    for process in processes:
        process.start()
    for process in processes:
        process.join()
